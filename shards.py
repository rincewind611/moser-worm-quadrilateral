#!/usr/bin/env python3
"""Build independent Lean shard artifacts or assemble them on an isolated checkout."""

import argparse
from contextlib import contextmanager
import fcntl
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import hashlib
import json
import os
import platform
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

GEN = "MoserWorm.UpperBound.Certificate.Generated"
MAIN = "MoserWorm.UpperBound.Main"
SHARD = re.compile(re.escape(GEN) + r"\.Shard([0-9]+)\Z")


def module_path(name, suffix):
    return Path(*name.split(".")).with_suffix(suffix)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prerequisites(graph, targets):
    needed = set()
    frontier = list(targets)
    while frontier:
        name = frontier.pop()
        if name not in needed:
            needed.add(name)
            frontier.extend(graph[name])
    return needed


class Run:
    def __init__(self, root, output, timeout, *, memory_mib=None, supervised=False):
        self.root = root
        self.output = output
        self.timeout = timeout
        self.memory_mib = memory_mib
        self.supervised = supervised
        self.log_dir = self.output / "logs"
        self.log_dir.mkdir(parents=True, exist_ok=True)
        source_dir = root / module_path(GEN, ".lean").with_suffix("")
        manifest_path = source_dir / "manifest.json"
        self.manifest = json.loads(manifest_path.read_text())
        if self.manifest.get("complete") is not True:
            raise ValueError("generated certificate is incomplete")
        self.graph = {m["name"]: m["dependencies"] for m in self.manifest["modules"]}
        self.shards = sorted(
            (name for name in self.graph if SHARD.fullmatch(name)),
            key=lambda name: int(SHARD.fullmatch(name)[1]),
        )
        expected = [f"{GEN}.Shard{i}" for i in range(self.manifest["shards"])]
        if self.shards != expected or not self.shards:
            raise ValueError("generated manifest has an invalid shard list")
        self.verify = self.manifest["sha256"]
        self.artifacts = output / "artifacts"
        self.library = root / ".lake/build/lib/lean"
        self.lean_path = None
        self.build_id = None

    def checked_source(self, name):
        path = self.root / module_path(name, ".lean")
        if name in self.graph:
            expected = self.verify[name]
            if sha256(path) != expected:
                raise ValueError(f"generated source digest mismatch for {name}")
        return path

    def command(self, name, cmd, env=None):
        started = time.monotonic()
        with (self.log_dir / f"{name}.log").open("w") as log:
            with subprocess.Popen(cmd, cwd=self.root, env=env, stdout=log,
                                  stderr=subprocess.STDOUT,
                                  start_new_session=not self.supervised) as child:
                try:
                    status = child.wait(timeout=self.timeout)
                except BaseException:
                    if self.supervised:
                        child.kill()
                    else:
                        os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
                    raise
            elapsed = time.monotonic() - started
            print(f"elapsed_seconds={elapsed:.3f} exit_status={status}", file=log)
        if status != 0:
            raise RuntimeError(f"{name} failed, see {self.log_dir / (name + '.log')}")
        print(f"{name} completed in {elapsed:.2f}s", flush=True)

    def set_lean_path(self):
        self.lean_path = subprocess.check_output(
            ["lake", "env", "printenv", "LEAN_PATH"], cwd=self.root, text=True,
            timeout=self.timeout,
        ).strip()
        digest = hashlib.sha256()
        version = subprocess.check_output(["lean", "--version"], cwd=self.root)
        digest.update(version)
        digest.update(platform.system().encode())
        digest.update(platform.machine().encode())
        prefix = module_path(GEN, ".lean").with_suffix("")
        files = [self.root / path for path in ("lean-toolchain", "lakefile.toml", "lake-manifest.json")]
        files.extend(path for path in (self.root / "MoserWorm").rglob("*.lean")
                     if not path.is_relative_to(self.root / prefix))
        files.append(self.root / prefix / "manifest.json")
        for path in sorted(files):
            digest.update(str(path.relative_to(self.root)).encode() + b"\0")
            digest.update(bytes.fromhex(sha256(path)))
        self.build_id = digest.hexdigest()

    def reusable(self, name):
        self.checked_source(name)
        artifact = self.artifacts / module_path(name, ".olean")
        try:
            receipt = json.loads(artifact.with_suffix(".json").read_text())
            return receipt == {"build": self.build_id, "sha256": sha256(artifact)}
        except (FileNotFoundError, ValueError):
            return False

    def compile(self, name, *, metrics=False, install=False, certificate=None):
        source = self.checked_source(name)
        destination = self.artifacts / module_path(name, ".olean")
        destination.parent.mkdir(parents=True, exist_ok=True)
        lean_env = {
            **os.environ,
            "LEAN_PATH": self.lean_path,
            "LEAN_NUM_THREADS": "1",
        }
        with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
            temp_output = Path(temporary) / destination.name
            source_root = self.root
            if certificate is not None:
                source_root = Path(temporary) / "source"
                source = source_root / module_path(name, ".lean")
                source.parent.mkdir(parents=True)
                generator = Path(__file__).with_name("leaf_checkpoints.py")
                with source.open("w") as generated:
                    subprocess.run(
                        [sys.executable, str(generator), "--root", str(self.root),
                         "--certificate", str(certificate), "--shard", SHARD.fullmatch(name)[1]],
                        stdout=generated, check=True, timeout=self.timeout,
                    )
            command = ["lean", f"--root={source_root}", "-o", str(temp_output), str(source)]
            if self.memory_mib is not None:
                command[1:1] = ["-M", str(self.memory_mib), "-j", "1"]
            if metrics:
                command = ["/usr/bin/time", "-v", *command]
            self.command(name, command, lean_env)
            temp_output.replace(destination)
            receipt = {"build": self.build_id, "sha256": sha256(destination)}
            temp_receipt = Path(temporary) / "receipt.json"
            temp_receipt.write_text(json.dumps(receipt) + "\n")
            temp_receipt.replace(destination.with_suffix(".json"))
        if install:
            self.install(destination, module_path(name, ".olean"))

    def install(self, artifact, relative):
        target = self.library / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as temporary:
            staged = Path(temporary) / target.name
            shutil.copy2(artifact, staged)
            staged.replace(target)

    @contextmanager
    def build_lock(self):
        directory = self.root / module_path(GEN, ".lean").with_suffix("")
        key = hashlib.sha256(str(directory.resolve()).encode()).hexdigest()
        path = self.root / ".lake/locks" / (key + ".lock")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a+") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def prepare(self, assembly):
        if assembly:
            generated = prerequisites(self.graph, [GEN + ".Assembly"])
            targets = sorted(name for name in generated if not SHARD.fullmatch(name)
                             and name not in {GEN + ".Assembly", GEN + ".Tree"})
            targets.extend(["MoserWorm.Common.Audit", "MoserWorm.UpperBound.Certificate.GeometricSound"])
        else:
            targets = [GEN + ".Tries"]
        for name in prerequisites(self.graph, [name for name in targets if name in self.graph]):
            self.checked_source(name)
        for target in targets:
            self.command("prepare-" + target, ["lake", "build", target])

    def assemble(self, batches):
        for name in self.shards:
            self.checked_source(name)
            relative = module_path(name, ".olean")
            candidates = [folder / relative for folder in batches if (folder / relative).is_file()]
            if len(candidates) != 1:
                raise ValueError(f"expected one compiled artifact for {name}, got {len(candidates)}")
            artifact = candidates[0]
            receipt = json.loads(artifact.with_suffix(".json").read_text())
            if receipt != {"build": self.build_id, "sha256": sha256(artifact)}:
                raise ValueError(f"incompatible or damaged artifact for {name}")
            self.install(artifact, relative)
        for name in [GEN + ".Tree", GEN + ".Assembly", MAIN]:
            self.compile(name, install=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=6 * 3600, help="seconds per command")
    actions = parser.add_subparsers(dest="action", required=True)
    prepare = actions.add_parser("prepare")
    prepare.add_argument("--assembly", action="store_true")
    shards = actions.add_parser("shards")
    shards.add_argument("--jobs", type=int, default=1)
    shards.add_argument("--checkpoint-certificate", type=Path,
                        help="experimentally check the same leaf data in short arithmetic blocks")
    shards.add_argument("--metrics", action="store_true", help="use GNU time -v on Linux")
    shards.add_argument("--ids", type=int, nargs="+", help="compile only these pilot shard IDs")
    shards.add_argument("--groups", type=int, default=1)
    shards.add_argument("--index", type=int, default=0, help="zero-based worker group")
    assemble = actions.add_parser("assemble")
    assemble.add_argument("batches", type=Path, nargs="+", help="each worker's artifacts directory")
    args = parser.parse_args()

    run = Run(args.root.resolve(), args.out.resolve(), args.timeout)
    if args.action == "prepare":
        with run.build_lock():
            run.prepare(args.assembly)
        return
    run.set_lean_path()
    if args.action == "assemble":
        with run.build_lock():
            run.assemble([path.resolve() for path in args.batches])
        return
    if args.jobs < 1 or not 0 <= args.index < args.groups:
        parser.error("jobs and groups must be positive and index must identify a group")
    ids = args.ids if args.ids is not None else range(args.index, len(run.shards), args.groups)
    if len(set(ids)) != len(ids) or any(not 0 <= i < len(run.shards) for i in ids):
        parser.error("shard IDs must be distinct and in range")
    certificate = args.checkpoint_certificate
    if certificate is not None:
        certificate = certificate.resolve()
        expected = run.manifest["inputs"]["files"]["manifest.json"]
        if sha256(certificate / "manifest.json") != expected:
            parser.error("checkpoint certificate does not match the generated manifest")
    remaining = iter(ids[args.jobs:])
    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        def submit(index):
            return executor.submit(
                run.compile, run.shards[index], metrics=args.metrics, certificate=certificate,
            )

        active = {submit(index) for index in ids[:args.jobs]}
        while active:
            finished, active = wait(active, return_when=FIRST_COMPLETED)
            for task in finished:
                task.result()
            for _ in finished:
                index = next(remaining, None)
                if index is not None:
                    active.add(submit(index))


if __name__ == "__main__":
    main()
