# A convex cover of area 0.2451 for Moser's worm problem, checked in Lean 4

Moser's worm problem asks for the smallest area of a set in the plane that can cover every curve of length 1. Here the set is convex, and a curve may be rotated, translated and reflected.

This repository proves that a quadrilateral of area

    18120109480863131032171269599 / 73928817126400000000000000000 = 0.24510211559...

covers every such curve. Lean's kernel checks the whole argument, using only the axioms `propext`, `Classical.choice` and `Quot.sound`. There is no `sorry` and no `native_decide`.

**This is an extension of Ethan Keller's work.** The shape is Keller's quadrilateral shrunk by the factor 9975/10000. The method, the reduction from curves to finite cases and almost all of the Lean code are Keller's ([arXiv:2609.21968](https://arxiv.org/abs/2609.21968), [code](https://github.com/ethan-keller/moser-worm-improved-bounds)). Keller's bound was 0.2463322372....

**It is not the smallest area claimed.** The smallest claim we found, with reflections allowed, is an upper bound of 0.2436540 (rounded up), in a December 28, 2026 preprint listed under the contributor name wearewell124578 ([hexagon:2612.10495v1](https://hexagonmath.org/abs/2612.10495v1)). Its page calls the bound computer-assisted. Four other claims also fall below our 0.2451 result, all relying on computer checks:

- below 0.2436632, a 28-sided polygon from the same contributor, December 27, 2026 ([hexagon:2612.09363v1](https://hexagonmath.org/abs/2612.09363v1), in Chinese);
- below 0.243677, a fifteen-sided cover from the same contributor, conditional on its stated computer-assisted inputs, December 27, 2026 ([hexagon:2612.09032v1](https://hexagonmath.org/abs/2612.09032v1));
- below 0.243698, a nonagon by Junhui Choi, December 23, 2026 ([Zenodo 25560179](https://doi.org/10.5281/zenodo.25560179));
- below 0.243900, a hexagon by Tomás Correia, December 19, 2026 ([Zenodo 25421571](https://doi.org/10.5281/zenodo.25421571)).

As of our search on December 28, 2026, the closest result we know of that claims a full Lean proof is EveMissLab's quadrilateral of area 0.2452000020, also adapted from Keller's work and with reflections allowed ([AGPM pull request 2](https://github.com/EveMissLab/AGPM/pull/2), merged December 25, 2026). We have not checked any of these six area claims. If any of the five smaller ones holds, the area proved here is not the record.

## What is proved

```lean
theorem MoserWorm.upper_bound :
    IsConvexUniversalCover Kquad ∧ volume Kquad = ENNReal.ofReal (areaK : ℝ)
theorem MoserWorm.optimalArea_upper_bound :
    optimalArea ≤ ENNReal.ofReal (areaK : ℝ)
```

The definitions are Keller's, unchanged, in `MoserWorm/Common/Defs.lean`. The corners are

    (0, 0)
    (1061042479/1380000000, 0)
    (2277070789/5000000000, 46346886561/160000000000)
    (-978435905871333/10044676240000000, 21109544801917299/40178704960000000)

The theorem does not say that this is the smallest possible area, and it says nothing about covering without reflections. It covers curves of length exactly 1, as Keller's definitions state.

## What is new

1. A certificate for the smaller shape: 63,080 final cases with 865,147 weighted inequalities, using 3,350 trial placements.
2. A faster integer check for the slowest part of each case, with a proof that passing it implies Keller's check (`Kernel/Fast.lean`).
3. Smaller checks for the table of inequalities (`Kernel/RowSlice.lean`).

All changes to Keller's files are in `keller-9a33941.patch`.

## Check it

**Sources only, a few seconds, no Lean.** This confirms that Keller's commit, the patch and the certificate give exactly the files that were checked:

    git clone https://github.com/ethan-keller/moser-worm-improved-bounds moser
    git -C moser checkout 9a3394130fe4f7b1df6ffdeffda16601795d9ce4
    python3 prepare_sources.py moser

**Full proof, Linux.** `./build.sh WORKDIR JOBS` starts from a fresh clone, builds everything and compares the printed theorems and axioms with `evidence/original-audit.log`. Each leaf file is limited to 6 GiB of memory and the last three files to 13 GiB, so allow 7 GiB per job and at least 16 GiB in total. The original build took 15.7 hours with two jobs on a small server. The clean rebuild took about 14.5 hours with two jobs on a server with 2 processors, 16 GB of memory and 8 GiB of swap.

## Status

- Built November 18 to 19, 2026 with Lean 4.33.1. The printed statements and axioms are in `evidence/original-audit.log`. One late file, `Tree`, ran out of memory at two lower limits and passed at 13,312 MiB.
- The 7,885 leaf files, the two files that join them (`Tree`, `Assembly`) and the final theorem file `Main` were replayed with `leanchecker` on November 20 to 21. That uses the same kernel, so it is not an independent check. The other 111 generated files, Keller's library and Mathlib were not replayed.
- A clean rebuild from this package passed on December 26 to 27, 2026, on a new Ubuntu 24.04 server with Lean 4.33.1. It started from Keller's public repository at the commit above and compiled all 7,885 leaf files, then `Tree`, `Assembly` and `Main`. The printed theorems, area and axioms are byte-identical to `evidence/original-audit.log`. Mathlib was downloaded already compiled from its public cache, not rebuilt. This is the same Lean version and kernel run again by us, so it is not an independent check. The `SHA256SUMS` file of the package that was rebuilt has SHA-256 `e2b4543e8a73b54b0d8c499eaffa2f5aaeecc5faa0afc064e223676105857131`; only this README has changed since.
- No person outside the project has reviewed this.

## Credits and AI use

The shape, method and framework are by Ethan Keller. The certificate search, the faster check and the reviews were done with Claude (Anthropic). The Lean build and other checker changes were done with Codex (OpenAI). Michael King directed the work and is responsible for it.

License: Apache 2.0, as for Keller's code. See `NOTICE`.
