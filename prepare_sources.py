#!/usr/bin/env python3
"""Turn a checkout of Keller's project into the sources of this proof, and check every generated file.

usage: prepare_sources.py CHECKOUT      (needs Python 3.9+ and git; no Lean, a few seconds)
The checkout must be ethan-keller/moser-worm-improved-bounds at commit 9a33941.
"""
import hashlib, os, subprocess, sys
from pathlib import Path

here = Path(__file__).resolve().parent
root = Path(sys.argv[1]).resolve()
os.environ["WORM_SCALE"] = "9975/10000"  # the generator reads the scale from here

# Keller's originals, by Git blob hash. Refuse anything else, so that the patch means what it says.
ORIGINAL = {
    "MoserWorm/Common/Defs.lean": "fe1337155ce78c57391dc5b116d2e19acebf4799",
    "MoserWorm/UpperBound/Main.lean": "ee2bd1d7ab5bb616315822cf8e14d6ea8eff4a7f",
    "MoserWorm/UpperBound/Shape.lean": "821790641b3a4dd3a4ea2aa979d617eb581081bf",
    "MoserWorm/UpperBound/Certificate/Spec.lean": "0054cdaf27a5a702141c30e4042697ed31d89409",
    "scripts/upper/exact.py": "5b3bc4d7e2ea022bf29565b2e5cbd7677b1de0da",
    "scripts/upper/export.py": "796bf4f2c91247fa71e21a9ea133269fffbbe313",
    "scripts/upper/search_model.py": "48951e42394f2053c7fae88fb95411b35362dd5b",
}
for name, want in ORIGINAL.items():
    data = (root / name).read_bytes()
    if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != want:
        sys.exit(f"{name} is not Keller's original; start from a clean checkout")
subprocess.run(["git", "apply", str(here / "keller-9a33941.patch")], cwd=root, check=True)

sys.path[:0] = [str(root / "scripts/upper"), str(root / "scripts")]
from export import export  # noqa: E402

out = root / "MoserWorm/UpperBound/Certificate/Generated"
out.mkdir(parents=True, exist_ok=True)
export(here / "certificate", out, integer_checker=True)

expected = dict(reversed(l.split("  ", 1)) for l in (here / "generated-sources.sha256").read_text().splitlines())
found = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()}
if found != expected:
    bad = sorted(k for k in set(found) | set(expected) if found.get(k) != expected.get(k))
    sys.exit(f"{len(bad)} generated files differ, first: {bad[:5]}")
print(f"sources ready: {len(found)} generated files, all as expected")
