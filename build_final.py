#!/usr/bin/env python3
"""Join the leaf files and compile the final theorem: Tree, Assembly, Main. usage: build_final.py CHECKOUT OUT"""
import sys
from pathlib import Path
from shards import Run

run = Run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), 6 * 3600, memory_mib=13312)
run.set_lean_path()
with run.build_lock():
    run.assemble([run.artifacts])
