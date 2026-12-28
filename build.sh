#!/usr/bin/env bash
# Rebuild the proof from nothing but this folder and Keller's public repository.
# Linux, git, Python 3.9+, and Lean via elan. usage: ./build.sh WORKDIR JOBS
# Memory limits: 6144 MiB per leaf file, 13312 MiB for each of the last three files, which run one at a time. Rerunning resumes.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1"; work=$(cd "$1" && pwd); jobs=$2
commit=9a3394130fe4f7b1df6ffdeffda16601795d9ce4
root=$work/moser; out=$work/output
gen=MoserWorm.UpperBound.Certificate
if [ ! -f "$work/sources-ready" ]; then
  rm -rf "$root"
  git clone https://github.com/ethan-keller/moser-worm-improved-bounds "$root"
  git -C "$root" checkout --detach "$commit"
  test "$(git -C "$root" rev-parse HEAD)" = "$commit"
  python3 -B "$here/prepare_sources.py" "$root"
  touch "$work/sources-ready"
fi
cd "$root"
lean --version
lake exe cache get
python3 -B "$here/shards.py" --root "$root" --out "$out" prepare --assembly
lake build $gen.Kernel.Fast
python3 -B "$here/build_shards.py" "$root" "$out" "$jobs"
python3 -B "$here/build_final.py" "$root" "$out"
lake env lean "$here/Audit.lean" | tee "$work/audit.log"
diff "$here/evidence/original-audit.log" "$work/audit.log"
echo "REBUILD PASSED: same theorems, same area, same three axioms"
