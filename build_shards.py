#!/usr/bin/env python3
"""Compile the leaf files with N workers, skipping those already done. usage: build_shards.py CHECKOUT OUT N"""
import sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shards import Run

run = Run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), 6 * 3600, memory_mib=6144)
run.set_lean_path()
todo = [n for n in run.shards if not run.reusable(n)]
print(f"{len(run.shards)} leaf files, {len(todo)} to do", flush=True)
start = time.time()
with ThreadPoolExecutor(int(sys.argv[3])) as pool:
    for _ in pool.map(run.compile, todo):
        pass
if not all(run.reusable(n) for n in run.shards):
    sys.exit("some leaf files are missing")
print(f"all leaf files compiled in {(time.time() - start) / 3600:.2f} h", flush=True)
