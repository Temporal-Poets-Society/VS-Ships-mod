# The shipwright

Builds a ship timber by timber from her outline and construction (`shipyard/ships/<code>/`), every meeting of two
timbers a declared joint: `python tools/shipwright/timber/make.py shipyard/ships/<code> <out>`. Pictures by
`timber/look.py`, the floors' free blocks by `timber/cells.py`, the viewer's page in `timber/viewer/`, the game's
files by `timber/game.py`, what she costs and her building steps by `timber/bom.py` and `timber/building.py` from
`shipyard/library/building/`. Her hull's form (the midbody-ends method and the sheer) is `timber/form.py`.

A change to the builder is proven against the last build: `make.py ... --same <old ship.pkl> --held` lists the
timbers gone, new and changed.

Tests: `tests/shipwright/test_timber_*.py` (pytest).

The caravel pilot's framework (design files, stages, members, pieces, mesh, layout and parity, `tools/ship.py`) was
retired by the author on 20 December 2026 and taken out under SH-0053; Git history keeps it.
