# Known-answer corpus

Objects whose invariants are known from the literature or follow from a
short argument, with the values mathcore must reproduce. CI checks every
entry (`mathcore/tests/test_corpus.py`).

| File | Objects |
|---|---|
| `graphs.toml` | named graphs: size, girth, diameter, radius, bipartiteness, planarity, Laplacian spectra, clique-complex homology, the Ramanujan property and Ihara poles, Ollivier–Ricci curvature; WL and isomorphism pairs |
| `knots.toml` | torus knots: Alexander polynomial, genus, crossing number, bridge index |
| `surfaces.toml` | triangulated sphere, torus and disc: Euler characteristic, discrete Gauss–Bonnet |
| `curves.toml` | plane curves: Newton polygon area, boundary points, genus |

Each entry names its `source`. A value marked "derived" follows from a
standard theorem cited next to it; the argument is short enough to check by
hand. Never copy a value from mathcore's output: the answers must come from
somewhere else.

## Format

Each file holds arrays of tables: `[[graph]]`, `[[pair]]`, `[[knot]]`,
`[[surface]]` and `[[curve]]`. An entry has a `name`, a `source`, the keys
that build the object, and at least one known value. The test validates
every entry against a fixed schema of allowed keys and their types, so a
misspelt key fails CI instead of silently disabling a check.

Graphs are built from `formula:<text>` (mathcore's formula parser),
`networkx:<name>` (a networkx generator called without arguments) or
`special:<name>`, a construction defined in the test: `shrikhande`,
`rook4`, `two_triangles`, `petersen_relabelled`, `rp2` and `prism16`.

## Not yet covered

- **Figure-eight knot (4₁)**: mathcore only builds torus knots, and 4₁ is not
  one. It needs a general knot representation (for example PD codes) first.
- **Klein bottle**: mathcore's surfaces are the sphere, the torus and open
  parametric patches; none is non-orientable. It needs a mesh with the
  Klein bottle's edge identification.
- **Integral homology**: Betti numbers are computed over the reals, so
  torsion is invisible. The RP² entry in `graphs.toml` records both answers:
  the real Betti numbers mathcore reports now, and the ℤ/2 torsion an exact
  Smith normal form must find (plan, Phase 7.5). Its check in the test is a
  strict expected failure until then.
