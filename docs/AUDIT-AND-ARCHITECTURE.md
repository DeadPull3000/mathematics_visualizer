# Visual Mathematical Discovery Engine: Audit, Architecture & Phased Plan

**Audited:** 2026-12-12 · commit `c67616f` (main) · ~5.9k LOC Python, ~11.7k LOC TypeScript

**Status:** Phase 0 is implemented on branch `fix/phase-0-security-correctness`, and Phase 1 on `feat/phase-1-foundation`, which builds on it. Each phase section ends with an outcome note: what changed, and what the implementation turned up beyond this audit.

**Verdict:** The feature set is unusually ambitious and broad, but the foundations under it will not hold. Three defects make the tool give wrong mathematical answers. One is a remote code execution hole. And the way requests are executed means a single 4-character input can freeze the server. None of these are hard to fix. The plan below orders the work so that correctness comes back first and new features come afterwards.

---

## 0. What exists today

The app has a FastAPI backend with 27 endpoints across 9 mathematical domains. The frontend is Next.js 16 with React 19 and draws results in a 3D force-graph viewport.

| Layer | State |
|---|---|
| Backend routes | 16 routers. Calls always go in one direction: `routes → services → math` |
| Backend math | Spectral topology, simplicial homology, knots, manifolds, circuits, algebraic varieties, TDA, WL, Ihara zeta, Ollivier-Ricci, tropical curves, GNN, SVD "oracle" |
| Tests | 31 pytest tests. All pass, in 2.85 s total |
| Frontend | 1 page, 51 `useState` hooks, 7 dropzones, 8 result views |
| Typecheck | `tsc --noEmit` passes with no errors |
| Lint | **Fails with 10 errors** |
| CI | **None** |
| Licence | **None** (the README says MIT) |

---

## 1. Audit findings

Severity key:
- **S1**: blocks release, or the app is giving wrong output right now
- **S2**: serious
- **S3**: worth fixing
- **S4**: hygiene

I reproduced every S1 and S2 finding below against the current checkout. The evidence is quoted.

### 1.1 Mathematical correctness: the findings that matter most

The whole point of this tool is to be *right*. Three defects break that.

#### S1: The Weisfeiler-Lehman domain states false theorems

`wl_test.py` returns `True` whenever 1-WL **cannot tell** two graphs apart. The field holding that value is named `is_isomorphic`, and `WLResultView.tsx:42` displays it as **"ISOMORPHIC (Mathematical Twins)"**. But 1-WL failing to tell two graphs apart does not mean they are isomorphic. That is the first thing any course teaches about the algorithm.

```
C_6  vs  C_3 ⊔ C_3
  truly isomorphic?              False
  engine reports is_isomorphic = True
  UI renders:                    'ISOMORPHIC (Mathematical Twins)'
```

The counterexample has six nodes, and a user can reach it straight from the default UI.

The fix:
- Rename the API field to `wl_indistinguishable`.
- Show "1-WL cannot distinguish these graphs", with an explicit caveat.
- Next to it, show an exact verdict from `nx.is_isomorphic`.

Students can then *see* the gap between the heuristic and the truth. Right now the product hides that gap, and it is exactly what students need to learn here.

#### S1: "Neural saliency" changes between runs and often returns all zeros without warning

`ml_engine.py` builds a new, **untrained** GCN for every request, with random Xavier initial weights and no seed. Here are three identical calls on the same graph:

```
barbell_graph(4,2), compute_gradient_saliency × 3
  [0.318, 0.318, 0.318, 1.0, 0.0, 0.0, 1.0, 0.318, 0.318, 0.318]
  [0.0,   0.0,   0.0,   0.0, 0.0, 0.0, 0.0, 0.0,   0.0,   0.0  ]
  [0.0,   0.0,   0.0,   0.0, 0.0, 0.0, 0.0, 0.0,   0.0,   0.0  ]
```

Two failures make this worse together:
- **No seed.** The "discovery" changes from run to run.
- **All-zero output.** Layer 2 uses `F.relu`. Whenever the random output weights come out negative, it kills every gradient. A large fraction of requests return all zeros as a result, and the UI shows that as a normal, uniform result rather than an error.

On top of that, the response cache keeps whichever random result came first for an hour.

This feature runs on the default topology domain, on every request. There are two acceptable options:
- Seed it, and describe it honestly as a *structural* diffusion probe. That is what it is: a function of the Laplacian, not of anything learned.
- Replace it with a measure that has a defensible definition, such as personalised PageRank, effective resistance or spectral centrality.

Showing the output of an untrained random network as insight is not acceptable.

#### S1: Boolean circuits are parsed with Python's operator precedence

`complexity.py` turns `XOR` into `^` and passes the string to `ast.parse`. In Python, `^` binds tighter than `and`. Standard Boolean precedence is the reverse: NOT, then AND, then XOR, then OR.

```
'a AND b XOR c'  →  root gate: AND     (a AND (b XOR c))
expected         →  root gate: XOR     ((a AND b) XOR c)
```

For any formula that mixes AND and XOR, the circuit depth, the critical path and the saliency overlay are all wrong. The fix is a dedicated precedence-climbing parser, instead of borrowing Python's rules.

#### S2: Failures are quietly turned into wrong answers

- `knot_theory.compute_alexander_polynomial` catches every exception and returns `"1"`, which is the Alexander polynomial of the unknot. A failed computation shows up as a confident, specific and wrong answer.
- `topology.compute_simplicial_homology` catches every exception and returns `[n_components, 0, 0]`. That quietly claims β₁ = β₂ = 0.

In a mathematics tool, a failed computation must show as "could not compute". It must never show as a value.

#### S2: The Conjecture Oracle has no statistical checks

`oracle.py` runs SVD on the raw matrix `[V, E, β₀, λ₁, 1]` **without scaling the columns**. The columns differ by orders of magnitude, so which vectors fall below the null-space threshold depends on the units, not on the mathematics.

It also lacks:
- a reported residual for each law
- validation on held-out samples
- a search for counterexamples
- any measure of significance

Discovered "conjectures" and status sentences sit in the same `list[str]`. The code then tells them apart by substring matching (`"No exact" not in c`).

Each discovered law should come with its residual and its sample size. It should also pass a check against freshly generated graphs. Without these, the output is just patterns in noise presented with nice formatting.

#### S3: Results can't be reproduced

`tda.py` draws its point clouds from the global `np.random` without a seed. So a saved exploration cannot be reproduced, which defeats the point of the Phase-5 exploration ledger.

---

### 1.2 Security

#### S1: Remote code execution via `POST /api/process-algebraic` and `POST /api/frontiers/tropical`

`algebraic.py:30` calls `sp.sympify(formula)` on user input that is never validated. `services/tropical.py:31` does the same with the tropical polynomial, so there are two entry points. SymPy's own documentation warns that `sympify` runs its input through `eval`. Reproduced:

```python
>>> sp.sympify("__import__('sys').version_info[0]")
3                                  # the import executed
>>> sp.sympify("open")
<built-in function open>           # builtins reachable
```

The endpoint needs no login, allows requests from any origin (CORS is open), and can be called from a browser. Anyone who reaches it can run arbitrary code as the server process.

**Fix this before anything else:**
- Do not rely on `sp.parse_expr` with `global_dict={}`: it also calls `eval`, so it is not a safe boundary.
- Parse with Python's `ast`, check every node against a whitelist of operators, variables and functions, and convert the tree directly to SymPy and NumPy. Nothing should ever call `eval`.
- Add a length cap, a node-count cap and a cap on constant sub-expressions, so inputs like `2**2**2**2**2` are rejected before they are computed.
- The same string also goes to `ne.evaluate`. Evaluate through the same whitelist instead.

This is what Phase 0 implemented, in `backend/expressions.py`.

#### S2: No authentication, authorisation or rate limiting anywhere

All 27 endpoints are open:
- Any caller can list, read, write and delete any session through `/api/sessions/*`.
- `SaveExplorationRequest.result_data: Any` writes JSON of any size and shape into the server's SQLite file.

There is no quota, no notion of who owns what, and no limit on abuse.

#### S2: Internal error text is sent to clients

Every route does `detail=f"...error: {exc}"`. Library internals, file paths and sometimes pieces of the input end up in the browser. Write the detail to the log and return only a correlation id.

#### S3: Dependency vulnerabilities

On the frontend, `npm audit --omit=dev` reports **26 vulnerabilities, 3 of them critical**. One of the critical ones is a middleware/proxy bypass in Next.js itself.

Many of the vulnerable packages come in through `shadcn`. `shadcn` is a CLI tool, but it is listed as a **runtime** dependency, so it pulls in `@modelcontextprotocol/sdk`, `systeminformation`, `ts-morph` and `sharp`. Moving it (and `@types/three`) to `devDependencies` removes most of that exposure at no cost.

On the Python side:
- `requirements.txt` pins only half its packages. `scipy`, `gudhi`, `torch`, `scikit-image`, `numexpr`, `ripser` and `scikit-learn` have no version pin.
- There is no lock file and there are no hashes, so two builds can produce different environments.
- `pytest` and `httpx` are installed into the production image.

---

### 1.3 How requests run, and performance

#### S1: 27 of 28 handlers are `async def` but do blocking CPU work

FastAPI runs `async def` handlers **directly on the event loop**, while plain `def` handlers go to a threadpool. Because of this, every heavy computation blocks the whole server: health checks, other users and SSE streams all stall until it finishes.

Together with the next finding, one request is enough to take the server down.

#### S1: Input limits are far higher than the algorithms can handle

`parsers.py` accepts up to 2,000 nodes and 10,000 edges. But `compute_simplicial_homology` builds the full clique complex using `nx.enumerate_all_cliques`, and the cost of that grows exponentially:

```
K_12:      96.7 ms
K_16:     504.3 ms
K_18:    2259.3 ms
K_20:   10844.1 ms      ← twenty nodes, eleven seconds
```

`K_25` would take minutes and `K_30` hours. Typing `K_25` is just four characters, and the server blocks on the event loop while it runs. Computing eigenvalues of the dense Laplacian with `eigh` costs O(n³), a second wall at about the same size.

Three more problems with the limits:
- **They are checked after the graph is built.** `G_400_400` spends 1.93 s building a 160,000-node grid before it is rejected.
- **No request model has any constraint.** No Pydantic request model has a single field limit:
  - `AlgebraicRequest.resolution` has no maximum. `resolution=2000` asks for a 64 GB array.
  - `TDARequest.num_points` has no maximum.
  - `BatchRequest.num_samples` has no maximum. `config.DEFAULT_BATCH_MAX_SAMPLES = 500` exists, but nothing reads it.
- **They are global.** Limits should be set per algorithm, based on measured cost. They should be checked before any work starts, and paired with a hard time limit.

#### S2: The response cache has no limit on memory size

`LRUTTLCache` caps the *number* of entries at 2048 but not their size. A large batch or isosurface response is several megabytes, so 2048 of them can reach gigabytes. The cache needs a total memory budget and a size cap per entry.

It also has no version in its key, so after a code change it keeps serving old results until they expire.

#### S3: Database connections are never closed

`storage._get_connection()` returns a connection that callers use in a `with` block. For SQLite, `with conn` commits or rolls back, but it does **not** close the connection. So every call leaks a connection until garbage collection.

Other database problems:
- WAL mode is not enabled.
- There is no index on `explorations.session_id`.
- IDs are cut down to 8 hex characters, which is only 32 bits. Duplicate IDs become likely at around 77k rows, and a duplicate raises `IntegrityError`, which shows as a 500.

#### S3: `stream_batch` can crash inside its own error handler

`except asyncio.CancelledError: log.info(..., idx)` uses `idx`. If the client cancels before the first loop iteration, `idx` doesn't exist yet and the handler itself throws an error.

---

### 1.4 Architecture

#### S1: The plugin registry is wired to nothing

`domains/registry.py` defines a `DomainManifest` registry and serves it at `/api/domains`. The frontend **never calls it**: `listDomainManifests` is dead code.

Instead, `types/domain.ts` hardcodes its own list, and the two lists don't match:
- The frontend has `combinatorics`; the backend doesn't.
- The backend has `manifold`; the frontend doesn't.
- Labels and colours differ between the two.

Adding one domain today means editing **nine files**, plus adding a new branch to the if-chain in `page.tsx`:
1. `models/x.py`
2. `services/x.py`
3. `routes/x.py`
4. `routes/__init__.py`
5. `registry.py`
6. `lib/api.ts`
7. `types/domain.ts`
8. a dropzone
9. a result view

That cost is what really limits how far this project can grow, and fixing it matters more than anything else in the plan.

#### S2: `services/` mostly just re-exports old modules

Eight of the fourteen files in `services/` are five-line files that only re-export something:

```python
"""Knot Theory computation service."""
from knot_theory import generate_torus_knot
__all__ = ["generate_torus_knot"]
```

The real logic still lives in flat top-level modules: `knot_theory.py`, `manifolds.py`, `complexity.py`, `algebraic.py`, `tda.py`, `wl_test.py`, `oracle.py` and `batch.py`. Each of them can be imported under two different names. The Phase-2 "modularisation" changed the folder structure but left the code where it was.

It also breaks the layering the refactor was meant to create. `tda.py` imports `from models import TDARequest`, so a math routine depends on an HTTP request schema.

#### S2: The backend is not a Python package

Imports are flat throughout (`from config import settings`). There is no `pyproject.toml`, no `__init__.py` at the root, and nothing that can be installed. The app only runs if the process's working directory is `backend/`. Tests, tooling and deployment all inherit that fragility.

#### S2: Configuration is hardcoded

`config.py` reads **no** environment variables, even though `.env.example` lists `PORT`, `HOST` and `LOG_LEVEL`. CORS origins are a hardcoded list of localhost addresses. So the app can't be deployed anywhere except a developer laptop without changing the code.

The Docker setup has a related bug. `docker-compose.yml` sets `NEXT_PUBLIC_API_URL` as an environment variable at **run** time. But Next.js bakes `NEXT_PUBLIC_*` values into the bundle at **build** time, which happens inside the Dockerfile, where that variable isn't set. The containerised frontend therefore always falls back to `http://127.0.0.1:8000`, so the Docker setup doesn't work as shipped.

#### S3: The Phase 6 routes are never cached

*Corrected after the first draft:* the three newest routes are correctly mounted under `/api/frontiers/` (`ihara`, `ricci`, `tropical`), so they do follow the naming pattern.

The real problem is in the cache middleware. It caches only the exact paths listed in a fixed `CACHED_PREFIXES` set, and the frontier routes are not in it. Nothing warns about this. Two possible fixes:
- Match the cache on the whole `/api` prefix.
- Better: move caching into the service layer, where it belongs.

#### S3: Unused code

The UI never calls `listDomainManifests`, `getCacheStats`, `clearCache`, `getSession` or `deleteSession`. Users can create sessions and save to them, but can never open or delete them, so the Phase 5 persistence only ever writes.

---

### 1.5 Frontend

#### S1: `page.tsx` is a single 1,171-line component with 51 `useState` hooks

`handleDiscover` is a 240-line chain of `if` branches, one per domain. Each branch repeats the same try/catch/finally and the same six lines for working out the error type. Each domain's result has its own nullable state variable, and the code clears all of them by hand at the start of every run.

This already causes problems:
- **No cancellation.** If you switch domains while a request is running, the old response can overwrite the new state.
- **No timeout.** Nothing in `lib/api.ts` has one, so if the backend hangs, the UI spins forever.
- **No retry and no caching.**
- **One loading state for everything.** Individual parts of the page can't show their own loading state.

#### S2: `lib/api.ts` is a 1,083-line copy of the Pydantic models, maintained by hand

There are two hand-written copies of the same schema, and only discipline keeps them in sync. FastAPI already publishes the API description at `/openapi.json`. This file should be generated from it, and the build should fail if the two drift apart.

#### S2: Props are mutated

`ResultView.tsx:855` does `result.topology.saliency_scores = newSaliency`. React won't re-render from this change, and it corrupts any shared or cached copy of the object. Lint catches this, but lint isn't enforced (see next).

#### S2: Lint fails on main

```
✖ 20 problems (10 errors, 10 warnings)
```

The errors include `react-hooks/immutability`, `react-hooks/set-state-in-effect` and unescaped entities. There is no CI, so nobody is warned.

#### S2: No accessibility support at all

There isn't a single `aria-*` attribute or `role=` anywhere in the frontend. You can't use the 3D viewport from the keyboard, screen readers get no text for any result, and modals don't manage focus. For a tool aimed at students, this is an ethical problem, and in most university deployments it would also block adoption.

#### S3: The heavy components aren't memoised

`ResultView.tsx` (872 lines) and `Microscope.tsx` (565 lines) use no `useMemo`, no `useCallback` and no `React.memo`. The parent holds 51 state variables, so every keystroke re-renders the 3D canvas and everything inside it.

#### S3: No frontend tests

There is no Vitest, no Testing Library and no Playwright. `package.json` has no `typecheck` script either.

---

### 1.6 Quality and operations

| Gap | Detail |
|---|---|
| **No CI** | There is no `.github/` folder. Lint fails and nothing reports it. |
| **Tests only check that endpoints respond** | 31 tests in 2.85 s. They assert HTTP 200 and that certain keys exist. None check known values, mathematical properties or counterexamples, and none would catch any finding in this report. |
| **No coverage measurement** | Coverage is unknown and not enforced. |
| **No `.dockerignore`** | `COPY . .` copies `venv/`, `data/explorations.db`, `__pycache__` and `.pytest_cache` into the image. |
| **Backend container runs as root** | The frontend image correctly switches to the `nextjs` user. The backend doesn't. |
| **Compose mounts source code over the built image** | `./backend:/app` hides the built image's code. That's fine for development but wrong for production. |
| **No `output: "standalone"`** | The final stage copies all of `node_modules`, so the image is several times larger than it needs to be. |
| **Python version mismatch** | The README says 3.13 and the Dockerfile uses 3.11. |
| **No LICENSE file** | The README says MIT. |
| **The two READMEs disagree** | The roadmap in the root README shows Steps 2–6 as not done, but Phase 6 is implemented. |
| **Stale branches** | `feat/step-1-scaffolding` and `feat/step-4-saliency`. The second is 62 commits behind main and has 1 unmerged commit. |
| **No observability** | No structured logging, metrics, tracing or error tracking. The `X-Process-Time-Ms` header is all there is. |

---

## 2. Improvements and additions worth making

### 2.1 Make the mathematics trustworthy: this is the differentiator

This is where the project can stand out, and it costs less than the feature work already done.

- **Show where each number came from.** Every invariant should carry:
  - the algorithm used and its complexity
  - whether the result is *exact* (symbolic or integer) or *numerical*, with an error bound if numerical
  - the library and version that produced it
  - how long it took

  Display exact and approximate results differently. Other visualisers in this space don't do this well, so the tool's honesty becomes a selling point.
- **A regression set of graphs with known answers.** Include Petersen, Möbius–Kantor, Heawood, the trefoil, the figure-eight knot, the Klein bottle, the Shrikhande/rook pair and C₆ vs 2C₃, each with invariants taken from the literature, and check them in CI. This set would have caught every bug in this report.
- **Property-based tests** using Hypothesis, checking for every generated graph that:
  - β₀ equals `nx.number_connected_components`
  - the Cheeger bounds really do bracket the conductance
  - λ₂ = 0 exactly when the graph is disconnected
  - the number of WL colour classes never decreases from one round to the next
  - Alexander polynomials are symmetric and satisfy Δ(1) = ±1
- **Show proof, not just a number.** β₁ already comes with explicit H₁ generators. Extend the same idea to other invariants:
  - planarity: an embedding, or a Kuratowski subgraph
  - bipartiteness: the two-colouring
  - isomorphism: the vertex permutation, or an invariant that tells the graphs apart

  "Here is *why*" beats "here is the number" for every audience the tool serves.
- **Exact arithmetic where it is affordable.** For example:
  - homology over ℤ using an integer Smith normal form. The current floating-point rank computation can't see torsion.
  - exact characteristic polynomials for small graphs
- **Statistical checks on the Oracle.** Scale the columns, report residuals, hold out some samples, actively search for counterexamples, and re-rank the conjectures that survive.

### 2.2 Turn nine special cases into a platform

- **One domain contract.** The backend declares each domain once, and the frontend reads that declaration. Each declaration covers:
  - id and label
  - input schema (JSON Schema) and result schema
  - which kind of renderer to use
  - a cost model
  - documentation

  Adding a domain then takes one backend module and one renderer: two files instead of nine.
- **A generated TypeScript client**, built from the live OpenAPI document, with a CI check that fails if it drifts.
- **A computation library separate from the web layer.** Call it `mathcore`: a pure library of graph, knot, manifold and variety routines, with no FastAPI, no Pydantic and no I/O. It can be tested on its own, published, and used from a notebook. That also gives researchers a second way to use the project.

### 2.3 New features worth prioritising

Ordered by value for the effort.

1. **Graph editor.** Edit directly in the viewport: add and remove vertices and edges, drag them, undo. Invariants update live as you edit. At the moment you type text and get a picture back, but students learn most from seeing how the numbers *change* when the graph changes.
2. **Comparison mode.** Show two or more objects side by side, with a table of how their invariants differ. The WL domain already needs this, and so does every "why are these different?" question.
3. **Parameter sweeps and animation.** Drag a slider for a parameter and watch the invariants change. Examples: ER density, torus knot (p,q), or the `t` already in `AlgebraicRequest`. This makes phase transitions visible.
4. **Shareable links.** Encode the whole object and the current view in the URL. This is essential for teaching and for bug reports.
5. **Export the mathematics, not just the picture.** Add SageMath, Macaulay2 and LaTeX/TikZ exports next to the existing Python and OBJ/STL ones.
6. **Guided labs.** `CurriculumModal` is a start. Store each lab as data, with checkpoints and checks of the student's answers.
7. **Notebook client.** A small Python client for `mathcore`, so a researcher can start in the UI and carry on in Jupyter.
8. **Real third-party plugins.** Once the domain contract is real, other people can add domains.

---

## 3. Target architecture

```
mathematics_visualizer/
├── packages/
│   ├── mathcore/                  # pure math. no HTTP, no Pydantic, no I/O.
│   │   ├── graph/                 # spectral, homology, families, certificates
│   │   ├── knot/  manifold/  variety/  tda/  frontiers/
│   │   ├── provenance.py          # Result[T]: value + exactness + bounds + cost
│   │   └── limits.py              # measured cost models per algorithm
│   │
│   ├── api/                       # FastAPI. transport only.
│   │   ├── app.py  config.py      # pydantic-settings, env-driven
│   │   ├── domains/               # one module per domain = the plugin unit
│   │   │   └── topology/ {manifest.py, schema.py, handler.py}
│   │   ├── runtime/               # executor pool, budgets, cancellation, cache
│   │   ├── persistence/           # repositories, migrations
│   │   └── observability/         # structured logs, metrics, tracing
│   │
│   └── web/                       # Next.js
│       ├── app/                   # routes; no business logic
│       ├── features/<domain>/     # input form + renderer, registered by id
│       ├── lib/generated/         # OpenAPI-generated client — never hand-edited
│       └── lib/runtime/           # query layer, cancellation, error boundaries
│
├── corpus/                        # golden objects + literature-sourced invariants
├── docs/
└── .github/workflows/
```

**Four rules hold the design together:**

1. **`mathcore` never imports from `api`.** A CI check enforces this. It is what lets the mathematics be tested and reused on its own.
2. **Every computation returns a `Result`, never a bare float.** A `Result` carries the value, whether it is exact, its error bound, the algorithm, the library versions and the cost.
3. **Every domain lives in one folder** that exports a manifest, an input schema and a handler. The frontend gets the list of domains from `/api/domains`, so the hardcoded `DOMAINS` array goes away.
4. **Nothing CPU-heavy runs on the event loop.** Short work uses plain `def` handlers, which FastAPI runs in a threadpool. Long work goes to a bounded process pool with a time limit and support for cancelling.

---

## 4. Phased implementation plan

There are eight phases:
- **Phase 0** is urgent.
- **Phases 1–3** are the structural work that makes everything after them cheap.

Durations assume one developer and are deliberately cautious.

---

### Phase 0: Stop the bleeding · ~3 days · **do this first**

Merge nothing else until this phase is done.

| # | Task | Done when |
|---|---|---|
| 0.1 | Replace `sympify` with `parse_expr`, an explicit symbol whitelist and `global_dict={}`. Cap formula length. Validate input to `ne.evaluate` | A test passes that checks `__import__('sys')` and `open` are rejected |
| 0.2 | Rename `is_isomorphic` to `wl_indistinguishable`. Add an exact `nx.is_isomorphic` verdict. Rewrite the UI text | `C_6` vs `C_3 ⊔ C_3` shows "1-WL cannot distinguish — but these are NOT isomorphic" |
| 0.3 | Seed the GNN with `torch.manual_seed`. Detect the dead-ReLU case and return "saliency unavailable" instead of zeros | Three identical calls return the same vector, and it isn't all zeros |
| 0.4 | Stop `compute_alexander_polynomial` and `compute_simplicial_homology` from quietly falling back. Report the failure in the response instead | Failures show as `status: "failed"`, never as a value |
| 0.5 | Add `ge`/`le`/`max_length` constraints to **every** request model | `resolution=2000`, `num_points=10**6` and `num_samples=10**6` all return 422 |
| 0.6 | Hard-cap clique-complex homology by vertex count and edge density. Check formula parameters *before* building the graph | `K_25` returns a clear "too large for exact homology" in under 50 ms |
| 0.7 | Change all 27 handlers from `async def` to `def` | A slow request no longer blocks `/health` |
| 0.8 | Stop returning raw exception text. Log it with a correlation id and return only the id | No 4xx or 5xx response body contains library internals |
| 0.9 | Move `shadcn` and `@types/three` to `devDependencies`. Run `npm audit fix`. Upgrade Next.js to a version that fixes the critical advisory | `npm audit --omit=dev` reports no critical vulnerabilities |

**Phase complete when:** there is no RCE, no false theorem, no way for one request to take the server down, and no answer that is wrong without saying so.

#### Phase 0 outcome (implemented)

All nine tasks are done. Four of them differ from the plan above:

- **0.1:** The fix does not use `parse_expr`, because it also calls `eval`. The new `backend/expressions.py` parses with `ast`, accepts only whitelisted nodes, caps length, node count and constant size, and converts the tree straight to SymPy or NumPy. It closes both RCE entry points (algebraic and tropical) and replaces `numexpr` in the manifold domain.
- **0.3:** The topology viewport no longer trains an untrained GCN for its saliency overlay. With constant input features, 21 of 48 random initialisations collapsed to all-zero output. Every one that did not collapse (27 of 27) matched the closed form 1ᵀP², where P is the row-normalised A + I. The viewport now computes that closed form directly, so it is exact, deterministic and instant. The GNN playground is seeded, uses structural input features, and reports `saliency_status: "unavailable"` instead of zeros.
- **0.6:** Formula prechecks reject oversized graphs in under 50 ms. A full `K_25` request takes about 340 ms over HTTP, because the spectral analysis still runs. Exact homology is reported as `skipped` with a reason.
- **0.7:** Every handler except `/api/stream-batch` is now `def`. That one stays `async` and sends each sample to the threadpool. While a 6.2 s request ran, `/health` answered 13 probes with a median of 171 ms and a maximum of 1.57 s. On the old code `/health` did not answer within 30 s. The remaining delay comes from the GIL, and the process pool in 4.1 removes it.

**Found and fixed during implementation:** these defects were missing from this audit, or found but left out of the Phase 0 table.

| # | Defect | Fix |
|---|---|---|
| 0.10 | Boolean circuits used Python precedence (§1.1) | Precedence-climbing parser: NOT > AND > XOR > OR. Same-operator chains without parentheses are one gate with unbounded fan-in. Gate ids are deterministic |
| 0.11 | Girth was taken as the shortest cycle in a cycle basis. That is wrong on 5 of 400 random graphs; for example `gnm(14, 22, seed=55)` gave 4, but the true girth is 3 | Use `nx.girth`, in both the classifier and the Ihara service |
| 0.12 | The algebraic solver's 3 s timeout never fired, because a `ThreadPoolExecutor` used in a `with` block waits for its threads on exit | A module-level executor in `backend/timeouts.py`. Note: a thread that has timed out keeps running until it finishes, which 4.1 fixes |
| 0.13 | Extracting H₁ generators had no bound. One `ER_1000_0.018` request ran for more than 120 s and blocked `/health` for more than 30 s | Budgets on simplices, boundary-matrix size and generator count. The same request now finishes in 6.2 s |
| 0.14 | Homology raised a `TypeError` on graphs whose node labels mix types | Cliques are enumerated on integer indices |
| 0.15 | If the Ollivier–Ricci LP failed, it quietly used W₁ = 1.0 | Raises an error instead |
| 0.16 | The narrator stated the Euler–Poincaré formula wrongly | Uses the alternating sum over all k |
| 0.17 | The algebraic view said "Smooth" or "Trivial ideal" even when the exact solver had not run | Text depends on `symbolic_status`. "Smooth" appears only when 1 is in the Gröbner basis |
| 0.18 | `T(p,q)` with gcd(p,q) ≠ 1 is a link, not a knot, but it was accepted | Rejected with a clear message. The Alexander polynomial uses exact division and raises if there is a remainder |
| 0.19 | Invalid tropical input returned genus 0 | Returns 400 |
| 0.20 | `ER_n_p` graphs had no seed, so results could not be reproduced | Default seed 0. `ER_n_p_seed` is accepted |
| 0.21 | Unbound `idx` in the `stream_batch` error handler (planned as 4.5) | Fixed |

**Verification:**
- **Backend:** 134 tests pass (31 existing, 103 new, in `tests/test_phase0_safety.py`).
- **Negative control:** a targeted subset of the new tests run against `main` gives 10 failures and 5 passes, so the tests do detect the original defects. One of the failures was a side-effect test, which showed that the RCE really writes a file.
- **Frontend:** `tsc --noEmit` is clean and `next build` succeeds on Next 16.5.1. `npm audit` went from 26 vulnerabilities (3 critical) to 0.
- **Lint:** still 10 errors, the same ones as before Phase 0. They are task 1.5.

**Not done yet:**
- TDA point clouds are still unseeded (task 6.2).
- There is still no authentication or rate limiting (tasks 4.4 and 6.6).
- A computation that has timed out cannot be killed (task 4.1).
- Some dev tools want Node ≥ 20.19. Next.js itself needs ≥ 20.9.

---

### Phase 1: Foundation · ~1 week

| # | Task |
|---|---|
| 1.1 | Add a `pyproject.toml` and make the backend an installable package with absolute imports throughout. Move the real logic out of the flat top-level modules into the package, and delete the eight re-export files |
| 1.2 | Use `pydantic-settings` so every setting comes from the environment. Read `CORS_ORIGINS` from config. Make `.env.example` match what the code actually reads |
| 1.3 | Lock dependencies with hashes using `uv` or `pip-tools`. Separate production from development dependencies. Keep only one of `gudhi` and `ripser`, since both compute persistent homology |
| 1.4 | **Add CI** with GitHub Actions: ruff, mypy, pytest with a minimum coverage, `tsc --noEmit`, eslint, `npm audit` and a Docker build. Turn on branch protection for `main` |
| 1.5 | Fix the 10 lint errors, including the prop mutation in `ResultView.tsx` (line 868 after Phase 0). Add a `typecheck` script |
| 1.6 | Fix the Docker setup:<br>• add `.dockerignore` for both images<br>• run the backend as a non-root user<br>• set `output: "standalone"`<br>• pass `NEXT_PUBLIC_API_URL` as a build argument<br>• remove the source bind-mount and the obsolete `version:` key from compose<br>• use the same Python version everywhere |
| 1.7 | Add a `LICENSE` file. Merge the two READMEs into one accurate document. Delete the stale branches |

**Phase complete when:** builds are reproducible, CI passes and is required for merging, and the app can be deployed somewhere other than a laptop.

#### Phase 1 outcome (implemented)

- **1.1 Package:**
  - The backend is now the installable package `mde`, using a `src/` layout, `pyproject.toml` and hatchling.
  - The eight flat modules replaced their re-export stubs in `services/`. `ml_engine.py` became `services/gnn.py`, and `topology.py` became `services/graph_invariants.py`.
  - Package `__init__` files no longer re-export anything, so every name has a single import path. All imports are absolute, and ruff now rejects relative imports.
  - Tests import the installed package instead of changing `sys.path`.
- **1.2 Settings:**
  - Every setting comes from `MDE_*` environment variables or `.env`, through `pydantic-settings`. An invalid value stops the server at startup.
  - CORS origins are configurable. Credentialed CORS is off, because the API uses no cookies.
  - The SQLite file lives in `MDE_DATA_DIR` and is created on first use rather than at import.
  - Tests now use a temporary directory; before, they wrote into the developer's real database. Connections are closed after each transaction, which pulls part of 6.3 forward.
  - There are three `.env.example` files, one for each thing that reads them: backend, frontend and compose.
- **1.3 Dependencies:**
  - `uv.lock` pins 73 packages for every platform, with hashes. The first lock reproduces the environment the tests had passed in, exactly.
  - Development tools sit in a separate dependency group.
  - `gudhi` and `numexpr` are removed, since nothing imports them any more.
  - Linux gets the CPU-only PyTorch wheels; the default wheels would add several GB of CUDA libraries.
  - Python 3.13 is used everywhere.
- **1.4 CI:** `.github/workflows/ci.yml` has three jobs.
  - **Backend:** ruff, mypy, and pytest with a coverage floor of 80% (currently 82%).
  - **Frontend:** typecheck, lint, `npm audit --omit=dev --audit-level=high`, and build.
  - **Docker:** builds both images, starts them, waits for their health checks, then runs a smoke test.
  - Mypy runs with `check_untyped_defs`. Its 28 findings were fixed without changing behaviour.
  - Ruff made 216 automatic fixes. `zip` calls that pair nodes with per-node vectors now use `strict=True`.
  - **Not done:** branch protection, which needs a repository admin. Python dependency auditing (`pip-audit`) is not in CI yet.
- **1.5 Lint:** ESLint went from 10 errors and 10 warnings to none.
  - Three effects that set state synchronously were rewritten as React recommends.
  - The props mutation in `ResultView` is now local state. As a side effect, the GNN playground's saliency appears on the graph straight away, instead of on the next unrelated re-render.
- **1.6 Docker:**
  - Both images run as non-root users and have health checks. The backend's `.dockerignore` is an allowlist.
  - The frontend uses standalone output, giving a 333 MB image. `NEXT_PUBLIC_API_URL` is a build argument, and I checked that it ends up in the bundle.
  - Compose no longer mounts the source over the image or uses the obsolete `version:` key, and it keeps data in a named volume.
  - The backend image installs the locked dependencies with uv and no longer needs a compiler. It is 1.94 GB, of which PyTorch is 750 MB.
  - I ran the CI build, start-up and smoke-test sequence locally and it passed.
- **1.7 Licence and READMEs:**
  - `LICENSE` is MIT, with the copyright holder named in the README.
  - There is now one README, at the repository root. The app-level README is deleted, and the frontend's boilerplate README just points to the root one.
  - The stale branches' remote copies are already deleted. The local copies remain until the owner decides what to do with them.

---

### Phase 2: Extract `mathcore` · ~1.5 weeks

| # | Task |
|---|---|
| 2.1 | Create `packages/mathcore` and move every mathematical routine into it. It must not import FastAPI, Pydantic or `models`; this also fixes `tda.py` depending on the HTTP schema |
| 2.2 | Define `Result[T]`, holding the value, exactness (`exact`/`numeric`/`heuristic`), error bound, algorithm name, library versions and cost. Every public function returns one |
| 2.3 | Write `limits.py`: cost models per algorithm, based on measurements, with a `max_input_for(algorithm, budget)` query. The K_n timings above are the starting data |
| 2.4 | Build the regression set of graphs with known answers and check it in CI |
| 2.5 | Add Hypothesis property tests for the invariant relationships listed in §2.1 |
| 2.6 | Add an import-linter rule to CI that stops `mathcore` from importing `api` |

**Phase complete when:** the mathematics is a tested library with a minimum coverage level, and it can be used without the web app.

#### Phase 2 outcome (implemented)

- **2.1 Library:**
  - The mathematics now lives in `math-discovery-engine/mathcore`, a member of a uv workspace that also holds the backend.
  - This differs from the `packages/mathcore` path sketched in §3. A workspace gives the two Python packages one lock file and one virtual environment, and the frontend doesn't have to move.
  - Subpackages:
    - `graph`: parsing, summary, spectral, homology, saliency, families, isomorphism, sampling
    - `frontiers`: Ihara, Ricci, tropical
    - `knot`, `manifold`, `variety`, `circuit`, `tda`, `oracle` and `gnn`
  - Top-level modules: `provenance`, `limits`, `threads`, `calibrate`, `expressions`, `timeouts`.
  - mathcore imports no FastAPI, Starlette, Pydantic, settings or HTTP models:
    - TDA no longer takes the HTTP request model.
    - The algebraic solver takes its timeout as an argument.
  - Budgets that belong to an algorithm are now mathcore constants, and the API imports them.
  - PyTorch is the optional `gnn` extra.
  - The API's `services/` keeps only orchestration across several computations.
  - API responses are unchanged:
    - 76 requests covering every endpoint were recorded before the move and again after it.
    - They match, except for the intended fixes below.
    - Random TDA and batch outputs were compared by shape.
- **2.2 `Result[T]`:**
  - Every public computation returns a `Result` holding:
    - the value
    - its status: `ok`, `partial` or `skipped`
    - a note
    - a `Provenance`: the algorithm, its complexity, exactness (`exact`, `numeric` or `heuristic`), an error bound where one can be proved, library versions, the seed and the running time
  - Each field of a compound value can carry its own provenance. For example, a surface's Euler characteristic is exact while its curvatures are numerical.
  - The rules:
    - Invalid input raises `ValueError`.
    - Valid input over a budget returns `skipped` with a note naming the budget.
    - Internal failures raise and are never turned into plausible values.
  - Seven silent fallbacks were removed: the classifier's diameter, radius and clustering, Ihara's `[1.0]` coefficients, Ricci's zero diameter, the homology guess, the curvature eigensolver and tropical's catch-all.
  - The API reports a homology failure as `failed`, with a note, instead of a guess.
  - Eigenvalue error bounds follow from LAPACK's backward stability, n·ε·‖A‖₂, plus display rounding.
  - Exact isomorphism now returns the vertex mapping as a certificate. Batch and TDA results record their seeds.
- **2.3 Cost models (`limits.py`):**
  - There are 13 models, each a power law fitted to timings from `python -m mathcore.calibrate`. `max_input_for(algorithm, budget)` answers from them.
  - At its hard limit every algorithm takes at most 3.6 s on the reference machine. A test enforces a ceiling of 5 s.
  - **Found by calibrating:** NumPy and SciPy each bundle an OpenBLAS whose default thread pools oversubscribe many-core machines. On an 18-thread CPU this made a 1,000 × 1,000 eigendecomposition take 42 s instead of 0.4 s, and the API ran with those defaults. Now:
    - `mathcore.threads.limit_threads` caps the pools.
    - The API applies `MDE_BLAS_THREADS` (default 1) at start-up.
    - The Docker image sets the matching environment variables.
  - Exact isomorphism (VF2++) depends on the instance and is exponential in the worst case. Its model is a typical case, not a bound, so Phase 4's time limits must cover it.
- **2.4 Known-answer corpus (`mathcore/corpus/`):**
  - 13 graphs, 4 graph pairs, 6 torus knots, 3 surface families and 5 plane curves, each with a source.
  - Among them: Petersen, Möbius–Kantor, Heawood, the Shrikhande and rook's-graph pair, C₆ against 2C₃, the icosahedron, a flag triangulation of RP², the trefoil and T(5,3).
  - The checks: spectra, clique-complex Betti numbers, girth, diameter, Ramanujan property and Ihara pole moduli, Ollivier–Ricci curvature, WL and VF2++ verdicts with checked mappings, Alexander polynomials, genus, crossing and bridge numbers, Euler characteristics with discrete Gauss–Bonnet, and Newton polygons.
  - **It found a real bug:** the sphere mesh was an open cylinder with zero-area triangles at the poles, so χ = 0. The poles are now single vertices, and χ = 2.
  - Not yet covered:
    - the figure-eight knot, because mathcore builds only torus knots
    - the Klein bottle, because there is no non-orientable mesh
    - torsion: RP²'s H₁ = ℤ/2 is a strict expected failure until integral homology exists (7.5)
- **2.5 Property tests:** 16 Hypothesis properties. Among them:
  - β₀ equals the number of components.
  - Euler–Poincaré holds on K₄-free complexes.
  - The Laplacian's trace and its zero eigenvalues match the edge and component counts.
  - The Cheeger bounds bracket the brute-force conductance.
  - WL never merges colour classes, and a relabelled graph is found isomorphic with a valid mapping.
  - Invariants don't depend on vertex labels.
  - Torus knots' Alexander polynomials are symmetric and monic, with degree 2g.
  - Ricci curvature lies in [−2, 1], and on trees it follows Jost and Liu's closed form.
  - Newton polygons satisfy Pick's theorem.
  - Removing one vertex lowers χ by exactly 1.
  - CI runs a derandomised profile.
- **2.6 Enforcement:**
  - Two import-linter contracts: mathcore never imports the web layer, and only `mathcore.gnn` imports torch.
  - A CI job installs mathcore alone, checks that FastAPI and Pydantic can't be imported, then runs its tests and the contracts.
  - mathcore: 727 tests, 95% branch coverage, floor 90%. Backend: 92 tests, 85%, floor 80%.
  - A contract test checks that every public computation returns a `Result` with full provenance, and that the list of them is complete.
- **Other fixes found on the way:**
  - Torus knot sampling had no budget. It is now 720 points (24 × the largest p or q).
  - The oracle has its own row budget.
  - Ihara poles of equal modulus came out in LAPACK's order, which changes with the BLAS build. They are now sorted.
  - The JSON graph parser mistook malformed input for an old NetworkX version.
  - The workspace Docker image was rebuilt, started and smoke-tested.
- **Handed to later phases:**
  - The HTTP response cache stores degraded results, such as homology that failed, and serves them again (4.3).
  - Timed-out SymPy work keeps running in its thread (4.1).
  - The oracle returns an arbitrary basis of the null space when several laws hold at once, for example "V − E − 0.4988 β₀ − 0.5012 = 0" alongside β₀ = 1. Oracle v2 (Phase 7) should report a reduced basis.

---

### Phase 3: Domain plugin contract · ~1.5 weeks

This phase gives the most return for the effort. It is what turns nine special cases into a platform.

| # | Task |
|---|---|
| 3.1 | Define `DomainPlugin`: manifest, input JSON Schema, result schema, kind of renderer, cost model, documentation |
| 3.2 | Convert all nine existing domains to the contract. Generate the routes from the registry |
| 3.3 | Delete the hardcoded `DOMAINS` list in the frontend. The UI fetches `/api/domains` and builds input forms from each schema |
| 3.4 | Generate the TypeScript client from OpenAPI and delete the hand-written types in `lib/api.ts`. Add a CI check that fails on drift |
| 3.5 | Version the whole API as `/api/v1`. Make sure the `/api/frontiers/*` routes are cached like every other domain |
| 3.6 | Write `docs/adding-a-domain.md`, then test it by adding a tenth domain in under an hour |

**Phase complete when:** adding a new domain takes two files, and the frontend can't fall out of sync with the backend.

#### Phase 3 outcome (implemented)

- **3.1 Contract:**
  - `mde/domains/contract.py` defines `DomainPlugin`: id, name, summary, docs, category, input and result models, a `compute` function, a renderer kind, a cost-model key into `mathcore.limits`, examples, an optional legacy path, whether results may be cached, and an optional sidebar `Workspace`.
  - Registration fails at start-up if an id or legacy path is taken, the id is not a short slug, the cost model does not exist, or an example does not validate.
  - `GET /api/v1/domains` serves each manifest: input and result JSON Schemas, renderer, measured cost (hard limit, measured range, predicted seconds at the limit), examples and sidebar entry. Schemas are generated once at start-up.
- **3.2 Domains:**
  - 14 plugins, one module each, registered explicitly in `registry.py`. Nine have a sidebar workspace: surface, graph, knot, circuit, variety, batch, tda, isomorphism and the new polynomials domain. Five are used inside other views: oracle, gnn, ihara, ricci and tropical.
  - `POST /api/v1/domains/{id}` is generated from the registry, with operation id `compute_{id}`. A plugin's `ValueError` becomes 400 with its message. Anything else becomes 500 with a reference id, including a result that fails its own model, which the frontier routes used to report as a 400.
  - Nine per-domain route modules were deleted.
  - Recorded responses for 71 deterministic requests are byte-identical on the legacy paths and on their `/api/v1` successors. The exceptions are `/api/domains`, which changed shape on purpose, and the random TDA bar counts.
- **3.3 Frontend:**
  - The hard-coded `DOMAINS` list is gone. `hooks/useDomains.ts` fetches the manifests, and the sidebar shows loading, error and retry states.
  - Views are chosen by renderer kind, not by domain id. A domain with the generic `invariants-table` renderer gets a form built from its input schema and a results table built from its result schema (`components/generic/`). The graph polynomials domain uses this and needed no frontend code.
  - Pre-v1 ids (`topology`, `combinatorics`, …) are mapped to the new ones for saved sessions and the curriculum.
- **3.4 Generated client:**
  - `python -m mde.openapi` writes a deterministic OpenAPI document to `frontend/lib/generated/openapi.json`, and `openapi-typescript` generates `api.ts` from it.
  - Request types in `lib/api.ts` are now aliases of the generated ones.
  - Response types stay hand-written, because the UI relies on narrower shapes than some backend models declare (for example `KnotNode[]` where the backend says "list of objects"). `lib/api-drift.ts` makes `tsc` fail when their field names drift from the schema in either direction. Replacing them with precise backend models is Phase 5 work.
  - CI regenerates the document and fails on a diff, and `npm run check:api` fails when the types are stale.
- **3.5 Versioning and caching:**
  - Everything is under `/api/v1`. The old paths still answer, hidden from the schema, with `Deprecation: true` and a `Link: <…>; rel="successor-version"` header.
  - The cache policy is derived from the registry. The frontier domains are cached now, the sampled batch domain is not, and a legacy path shares cache entries with its successor.
- **3.6 Tenth domain:**
  - `docs/adding-a-domain.md` walks through adding a domain, using graph polynomials (`mathcore.graph.polynomials`).
  - The domain computes exact characteristic and Laplacian polynomials over the integers (Berkowitz), the spanning-tree count from the matrix-tree theorem, and the chromatic polynomial with the chromatic number, all factored over the integers.
  - The chromatic polynomial is computed block by block, since P(G) = ∏P(B)/x^(b−1). Bridges, cycles and cliques have closed forms. Other blocks are counted exactly by a subset programme over partitions into independent sets, capped at 15 vertices. Above the cap the result is `partial`, never a guess. On the Petersen graph this takes 4 ms, where `networkx.chromatic_polynomial` takes 53 s.
  - Cost model `graph.polynomials`: 2.5 s at the 60-vertex limit.
  - Tests check known answers (Petersen, Cayley's formula, K_{m,n}, cycles, cliques, trees, the 4 × 4 grid's 100,352 spanning trees). Hypothesis properties compare against brute-force colouring counts, reduced-Laplacian determinants and the edge and triangle counts in the characteristic polynomial's coefficients.
- **Checked end to end in a browser** (headless Edge, driven over the DevTools protocol, against the production build): the sidebar comes from the manifests; the generic form posts to the manifest's endpoint; the table shows Petersen's exact results; the 4 × 4 grid comes back partial with its note; the bespoke knot view still works.
- **Bugs found on the way:**
  - **Cache hits had no CORS headers.** The CORS middleware was the innermost layer, and the cache middleware returns hits without calling it, so browsers rejected every repeated identical computation. CORS is now the outermost middleware, with a regression test.
  - The curriculum's graph labs launched into the surfaces view.
  - The graph view's narration fell through to the generic narrator, because it sent the frontend's domain id. The narrator now accepts registry ids.
  - The tropical inspector in the variety view read a `formula` field that the API never sends.
  - A mathcore timeout test passed or failed depending on SymPy's cache. It now uses stubs that are always slow.
- **Numbers:** mathcore 804 tests at 95.0% branch coverage; backend 179 tests at 87.6%; ruff, mypy (87 files), import contracts, `tsc`, ESLint, `check:api` and `next build` pass.
- **Handed to later phases:**
  - The backend test `test_process_algebraic_cone` needs SymPy to solve within the 5 s budget, so it can fail on a heavily loaded machine. Phase 4's process pool and per-request time limits should make the budget a CPU budget.
  - A pre-existing, moderate npm advisory (ReDoS in `semver`, reached through the dev tools `conf` and `is-bun-module`). It is dev-only and does not fail the production audit in CI.

---

### Phase 4: Execution runtime · ~1 week

| # | Task |
|---|---|
| 4.1 | Run heavy work in a bounded process pool, with a time limit per request and support for cancelling. Use a queue that pushes back when full and returns a clear 503 |
| 4.2 | Turn long computations into jobs. The server returns `202` and a job id, reports progress over SSE, and offers a cancel endpoint. This reuses the SSE code that already works in `stream-batch` |
| 4.3 | Move caching out of the HTTP middleware and into the service layer. Key it on the normalised input plus the algorithm version. Add a total memory budget and a size cap per entry |
| 4.4 | Add rate limiting per IP (token bucket) and a cap on request body size |
| 4.5 | Add SSE heartbeats and reconnection to `stream_batch`. (The unbound `idx` was fixed in Phase 0) |

**Phase complete when:** under heavy load the server slows down instead of freezing, and large inputs become slow rather than fatal.

#### Phase 4 outcome (implemented)

- **4.1 Worker processes** (`mde/runtime/pool.py`, `worker.py`):
  - Every domain computation runs in one of `MDE_WORKERS` (default 2) long-lived worker processes, started with `spawn` on every platform.
  - A worker imports every domain's libraries, torch included, before it reports ready. Import time therefore never counts against a request's time limit. That import is not small: 18 s cold on the development machine under load, a few seconds normally.
  - The server does not wait for the workers. `/health` answers at once, and computations wait in line for the first ready worker.
  - Each computation has a hard limit: `MDE_REQUEST_TIMEOUT_SEC` (15 s) for requests, `MDE_JOB_TIMEOUT_SEC` (120 s) for jobs. Past it the worker is killed, the client gets 504 with a pointer to jobs, and a replacement starts in the background.
  - Cancelling (a job's DELETE) also kills the worker.
  - When every worker is busy and `MDE_MAX_QUEUE` requests are already waiting, new requests get 503 with `Retry-After` at once. Jobs may wait without that bound; instead at most `MDE_MAX_ACTIVE_JOBS` exist at a time.
  - A worker that dies is detected and replaced, and its request gets a 500 with a reference id.
  - Workers exit by themselves when the server dies: their pipe closes. This was checked after killing the server outright.
  - `MDE_WORKERS=0` runs computations on threads in the server instead, without a hard limit. The test suite uses it, because monkeypatching does not reach other processes.
- **4.2 Jobs** (`mde/runtime/jobs.py`, `routes/jobs.py`):
  - `POST /api/v1/jobs {domain, input}` returns 202 with `Location`.
  - `GET /api/v1/jobs/{id}` returns the state, timings, `complete`, `cache_hit`, an `error` (with the status the synchronous route would have given), and the result once finished.
  - `GET /api/v1/jobs/{id}/events` sends Server-Sent Events: one `state` event per change, with the job's sequence number as its id, plus keep-alive comments and `Last-Event-ID` resumption. The last event carries the result.
  - `DELETE` cancels, and answers 409 for a finished job.
  - Jobs are in memory, so a restart loses them. Finished jobs are kept for `MDE_JOB_TTL_SEC`, and at most `MDE_MAX_RETAINED_JOBS` of them.
  - "Progress" means the state and the elapsed time. The mathcore computations are single calls with no intermediate progress to report.
- **4.3 Result cache** (`mde/runtime/service.py`, `cache.py`):
  - The HTTP middleware cache is gone. Domain results are cached in the computation path, keyed by the domain id, its new `version` field, the mathcore version and the *validated* input. So a body with and without its defaults, or a legacy path and its v1 successor, share one entry, and an algorithm change never serves stale results.
  - The cache has a byte budget (`MDE_CACHE_MAX_BYTES`, 256 MiB), a per-entry cap (8 MiB; larger results are served but not stored), an entry cap and a lifetime.
  - Plugins now say what a complete result is (`complete=`: graph homology computed, variety symbolic stage complete, polynomials not partial, isomorphism verdict reached, GNN saliency available). Incomplete results carry `X-Result-Complete: false` and are never cached, so a timed-out symbolic stage is retried on the next request instead of being served for an hour.
  - Narration is no longer cached: it is templated text that is cheaper to produce than to hash.
  - Responses are serialised exactly as before: every deterministic response in the 76-request snapshot is byte-identical to Phase 3. The only differences are the new `version` field in the manifests and the random TDA bars.
- **4.4 Request limits** (`mde/middleware.py`, plain ASGI rather than `BaseHTTPMiddleware`, which buffers streams):
  - Bodies over `MDE_MAX_BODY_BYTES` (4 MiB) get 413. The check uses `Content-Length` before reading, or counts while reading a chunked body; the latter raises an `HTTPException`, because FastAPI turns any other exception raised while it reads a body into a 400.
  - A token bucket per client address (`MDE_RATE_LIMIT_PER_MINUTE` 240, burst 60) answers 429 with `Retry-After`. Health checks and CORS preflights are exempt. The README explains `--proxy-headers` for deployments behind a proxy.
  - CORS stays the outermost layer, so browsers can read 413, 429 and 503 responses. They can also read `Retry-After`, `X-Cache` and `X-Result-Complete`, which are now exposed.
- **4.5 Streams:**
  - `stream-batch` takes a `seed`. Sample *i* depends only on (seed, *i*), through `mathcore.graph.sampling.stream_seed`, which is SHA-256 and so the same in every process.
  - The first event, `meta`, carries the seed, and every sample has the id `seed:i`. A client reconnecting with `Last-Event-ID` continues the same ensemble after sample *i*.
  - Keep-alive comments go out while a sample is being computed, and `retry:` sets the reconnection delay.
  - The web client now parses event ids and reconnects after a dropped connection: up to 3 times in a row without progress, resuming each time. This was checked in Node against a server that drops the connection mid-stream: all 5 samples arrived, none twice.
- **Handed over from Phase 3:** `test_process_algebraic_cone` now runs with the maximum symbolic budget and checks that the symbolic stage completed. It tests what SymPy finds, not how fast.
- **Checked live** (uvicorn with 2 workers and a 0.5 s request limit):
  - `/health` answered in 5 ms while the workers were starting.
  - The first computation waited 15 s for a ready worker; the repeat was a cache hit in 4 ms, with CORS headers.
  - The variety example got a 504 after 0.59 s. As a job it succeeded in 0.76 s, and its event stream went running → succeeded.
  - Cancelling a running job killed its worker (restarts went from 1 to 2).
  - A 5 MB body got 413, and the 55th request of a burst got 429.
- **Numbers:**

  | Check | Result |
  |---|---|
  | mathcore | 805 tests, 95.0% branch coverage |
  | backend | 223 tests, 89.6% coverage. Includes 10 tests with real worker processes: every domain's example round-trips, time limit, cancel, full line, dead worker, unpicklable result, shutdown |
  | static checks | ruff, mypy (97 files) and the import contracts pass |
  | frontend | `tsc`, ESLint, `check:api` and `next build` pass |
- **Not done here:**
  - The Docker image was not rebuilt locally; CI's Docker smoke test covers it.
  - The web app does not yet offer "run as a job" when a request gets 504. It shows the 504's message, which says what to do. Phase 5 builds that on TanStack Query.

---

### Phase 5: Frontend rebuild · ~2 weeks

| # | Task |
|---|---|
| 5.1 | Adopt TanStack Query for caching, cancel-on-unmount, retries, and loading and error states. Give every call an `AbortSignal` and a timeout |
| 5.2 | Replace the 51 `useState` hooks with a reducer that has one slice of state per domain. Replace the 240-line if-chain with a lookup in the domain registry |
| 5.3 | Split `page.tsx` (1,171 lines), `ResultView.tsx` (872) and `Microscope.tsx` (565) into feature folders. Memoise the viewport and its children |
| 5.4 | **Accessibility:**<br>• semantic landmarks and labelled controls<br>• full keyboard navigation<br>• focus traps in modals and visible focus rings<br>• a text version of every visualisation<br>• `jsx-a11y` and axe checks in CI |
| 5.5 | Add an error boundary to each panel, so one failing renderer doesn't blank the whole page |
| 5.6 | Add Vitest and Testing Library for logic and components, and one Playwright smoke test per domain |

**Phase complete when:** the UI copes with switching domains, a slow backend and keyboard-only use, and it has tests.

#### Phase 5 outcome

Done on `feat/phase-5-frontend`.

- **5.1 Requests** (`lib/api.ts`, `app/providers.tsx`, `hooks/`):
  - Every client call takes an `AbortSignal` and has a timeout (60 s by default). A timeout becomes an `ApiError` with status 0 and a message saying so; a cancelled call stays an `AbortError`, which the UI ignores.
  - `ApiError` knows 504 (time limit) and 503/429 (busy, with `Retry-After`). TanStack Query retries only network errors and busy answers, at most twice, waiting what `Retry-After` asks.
  - The domain list is a query: fetched once, with a Retry button in the sidebar when it fails.
  - A computation is a mutation with its own `AbortController` (`useCompute`). Starting another run, switching domains or pressing Cancel aborts the one in flight, so a late answer can no longer overwrite the newer state.
  - After a 504 the action bar offers **Run as a background job**: the client submits a job, polls it (0.5 s, slowing to 2 s), shows its state, and deletes it if cancelled.
  - The batch stream can be stopped, and stops when the domain changes.
- **5.2 State:** `page.tsx` went from 1,171 lines and 51 `useState` hooks to 288 lines and none. The state is one reducer in `state/workbench.ts` (an input slice per kind of view, results keyed by renderer slot), with unit tests. The 240-line `if` chain is a lookup in `components/workbench/registry.tsx`: per renderer kind, the input panel, the labels and how to build the request. Domains without a bespoke view use the generic entry.
- **5.3 Rendering:**
  - The 3D view was rebuilt on every re-render, including a hover inside it, because its default props (`= []`, `= {}`) were new objects each time and the result views passed `.map(...)` results inline. The defaults are module constants now, the result views memoise what they derive, and the component is wrapped in `React.memo`.
  - The canvas took the window's width rather than its panel's, so every scene was drawn off-centre. It is now sized to its container with a `ResizeObserver`.
  - Not done: `ResultView.tsx` (885 lines) and `Microscope.tsx` (578) are still single files. They are presentational, and splitting them is a refactor with no behaviour to test; it fits better with the Phase 7 views.
- **5.4 Accessibility:**
  - Landmarks: a `banner` with the page's `h1`, a `nav` for the domains, `main`, `h2`/`h3` headings, a labelled input section and a `Results` region (`aria-busy` while computing).
  - A polite live region announces work in progress and "Result ready"; errors use `role="alert"`.
  - Controls have names. Toggles use `aria-pressed`. The upload area is a keyboard button (Enter or Space). The guided-labs dialog is a modal dialog that traps focus, closes on Escape and gives focus back.
  - The WebGL view is a labelled figure with a text summary (what it shows, how many vertices and edges, what clicking does). The numbers are in the tables next to every view.
  - Contrast: axe found grey text at 2.2–4.49:1 and accent text at 3.1–3.9:1. The muted greys are now one grey (`#989C9E`) that passes on every panel. The sage, rust and purple accents are lighter versions of the same hues (`#8FA698`, `#E2806A`, `#B08FDB`), in the backend's sidebar manifests too. The theme's button backgrounds keep the darker rust, because light text sits on them.
  - ESLint runs the full `jsx-a11y` recommended set, not just the few rules `eslint-config-next` turns on.
  - The misleading "Phase 6 · v1.0" badges and the fixed "Backend · localhost:8000" indicator are gone.
- **5.5 Error boundaries:** the input panel, the result view and the side panel each sit in a boundary (`catchError` from `next/error`). A crash shows a message and a Try again button in that panel only.
- **5.6 Tests:**

  | Suite | What it covers |
  |---|---|
  | Vitest + Testing Library (`npm test`) | 12 files, 57 tests: reducer, registry, schema forms, query retry policy, API client (timeouts, aborts, jobs, stream reconnection), action bar, panel boundary, sidebar, generic form, `useCompute`, dialog focus trap, the 3D view's memoisation |
  | Playwright (`npm run test:e2e`) | 12 tests against the real backend and the standalone build: the start page; each of the 9 sidebar domains computing its default input; the dialog's focus handling; a bad input reported and then cleared. The start page, the dialog and each computed result are checked with axe-core (WCAG 2.1 A and AA). The audit below adds the other states |

  CI runs Vitest in the frontend job, and Playwright in a new `e2e` job that installs the backend with uv and Chromium with Playwright, and uploads the report when it fails.
- **Dependencies:** `@tanstack/react-query`; for development, Vitest 4, jsdom, Testing Library, Playwright and axe-core. Vitest 3 pulled in critical advisories (tinypool, the mocker), so Vitest 4 it is. `npm audit --omit=dev` finds nothing; the full audit still reports the moderate `semver` advisory that was there before.

**Audit of Phase 5 (2026-12-26).** Every suite was run again and the claims above were tested. What that found, and fixed:

- **The axe claim was too broad.** This section used to say that every page state was checked. The other input modes, the view modes, the curvature tab, the side panel, lecture mode and error messages were not, and most of them failed: the active view-mode button had a contrast of 1.9–2.0:1 (made worse by the lighter accents), 11 fields had no label, two names did not match their visible text, and a table could not be scrolled from the keyboard. All fixed, and covered by `e2e/states.spec.ts`.
- **Four controls did nothing.** The "Advanced parameters" sliders (filtration radius, GNN layers, persistence threshold, homology degree) were never sent anywhere, and the backend has no such parameters. They are gone.
- **The memoisation claim had no test.** `GraphVisualizer.test.tsx` now checks that a hover keeps the same graph data and that an unchanged parent render does not reach the scene. Both tests fail on the version before the fix.
- **Vitest failed when the project was opened through a link** (a Windows junction). Its root is now the real path.
- **A new advisory** (`es-toolkit`, high, through Recharts) would have failed CI's audit step. Updated to 1.54.
- **The browser tests wrote to the developer's session database**, and did not wait for the workers. They now use a temporary `MDE_DATA_DIR` and wait for the new `/health/ready` (task 6.5), which answers 503 until a worker can compute. `/health/live` is the liveness check.
- **Known and moved to 6.3:** *Save Exploration* stores the wrong input (always the graph formula, labelled as an edge list), keeps no result for four of the nine domains (batch, TDA, isomorphism, graph polynomials), and sends the first save to a session called "default". The bug predates the rebuild, which carried it over. Fixed in 6.3.
- **Still unverified:** the Docker images since Phase 4 (Docker was not running here), and the CI workflow itself, since nothing has been pushed. The e2e job's install step was tried in a clean environment and works.

---

### Phase 6: Provenance, persistence and observability · ~1.5 weeks

| # | Task |
|---|---|
| 6.1 | Show provenance in the UI: exact vs numerical badges, error bounds, and the algorithm and cost for every invariant |
| 6.2 | Seed and record the random state for TDA and batch sampling, so a saved exploration replays exactly |
| 6.3 | Rewrite persistence:<br>• full UUIDs<br>• WAL mode<br>• close connections properly (done in Phase 1)<br>• indexes<br>• migrations with Alembic<br>• limits on payload size<br><br>Then build the UI for opening and deleting sessions on top of the existing `getSession` and `deleteSession` calls |
| 6.4 | Shareable links that encode the object and the current view |
| 6.5 | Observability:<br>• structured JSON logs with correlation ids<br>• Prometheus metrics<br>• OpenTelemetry traces<br>• split `/health` into separate liveness and readiness checks |
| 6.6 | Optional accounts (session cookie or OIDC) required for writing, with a quota per user |

**Phase complete when:** every result can be reproduced, traced back to how it was computed, and shared. A "discovery engine" needs this to be believed.

#### Phase 6 outcome (implemented)

- **6.1 Provenance.** Every one of the 14 domains returns `provenance` with its result: algorithm, exactness, cost, error bound, library versions, seed and time, for the whole and for each part (the graph domain has seven). A combined result claims only the exactness of its weakest part. The web app shows it in a panel under the result, and as a badge in the zeta, curvature, tropical and GNN inspectors.
- **6.2 Seeds.** Batch and TDA accept a `seed` and always report the one used. Seeds stay below 2^53, because JavaScript reads larger integers inexactly. Batch and stream now draw the same ensemble for the same seed; before, they used different schemes, so the batch domain's version went from 1 to 2.
- **6.3 Persistence.** `mde.persistence` replaces `storage.py`: Alembic migrations, WAL, full UUIDs, indexes and quotas.
  - An exploration is now the *request* that made a result, validated by its domain, not a copy of the result. Opening it computes it again. A sampled request without its seed is refused.
  - Databases from before keep their rows. Old explorations are listed but cannot be opened, because the input stored with them was wrong (see the audit of Phase 5).
  - The Session Vault can now open and delete, and it shows errors.
- **6.4 Share links.** The request and the view mode, compressed into the URL's fragment, which browsers do not send to servers. Decoding caps the size before and during decompression. Inputs too large for a 16,000-character link must be saved to a session instead.
- **6.5 Observability.** Request ids (`X-Request-ID`) on responses and on every log line, worker processes included; JSON logs with `MDE_LOG_FORMAT=json`; Prometheus counters at `/metrics`; OpenTelemetry traces with the optional `otel` extra. Liveness and readiness were split in the audit of Phase 5.
  - Found on the way: unexpected errors (HTTP 500) were sent without CORS headers, so a browser could not read them or their reference id. They are now answered inside the CORS middleware.
- **6.6 Ownership: different from the plan.** There are no accounts. Each browser makes a random workspace key and sends it with session requests; the server stores only its SHA-256. Writing without a key gets 401, and another workspace's session answers 404. Quotas are per workspace (200 sessions of 500 explorations each).
  - Why: the app stores nothing that identifies a person, and accounts would need an identity provider that a local install does not have. The key works like a secret link: whoever has it has the workspace, and a lost key cannot be recovered.
  - It does not stop one person from making many keys, so the quota limits accidents, not abuse. Put the API behind a proxy with real sign-in before opening it to the internet.
  - Sessions from before keys existed have no owner. Everyone can see them, and anyone with a key can add to or delete them.
- **Checks:** 805 mathcore, 292 backend and 88 frontend unit tests, and 32 browser tests in Edge with axe. One browser test shares a random sample and checks that a second browser computes the same data from the link. The migration was tried on a copy of a real database from before. Not checked: the Docker images, since Phase 4, and CI, which has never run because nothing has been pushed.

---

### Phase 7: New capabilities · ongoing

Work through the list in §2.3 in order. Each item is now a self-contained change instead of a nine-file edit.

| Priority | Item |
|---|---|
| 1 | Interactive graph editor with live recomputation |
| 2 | Comparison mode with an invariant diff |
| 3 | Parameter sweeps and animation |
| 4 | Oracle v2: scaled columns, residuals, held-out validation, counterexample search |
| 5 | Exact integer homology (Smith normal form, torsion) |
| 6 | Proof objects for every yes/no invariant |
| 7 | SageMath / Macaulay2 / TikZ export |
| 8 | Guided labs stored as data, with answer checking |
| 9 | `mathcore` notebook client on PyPI |
| 10 | Third-party domain plugins |

#### Phase 7 outcome

Done on `feat/phase-7-capabilities`. All ten items are built; item 9 is not on PyPI.

- **7.1 Graph editor** (`lib/drawing.ts`, `components/workbench/GraphEditor.tsx`). A **Draw** tab next to the edge list: add, move, join and delete vertices by mouse or keyboard, with undo. It recomputes 0.4 s after the last change, and can take over the graph on screen. Up to 60 vertices. Positions are part of the input, so a link or a saved result opens with the same drawing.
- **7.2 Comparison** (`lib/facts.ts`, `components/explore/ComparePanel.tsx`). Up to four pinned results per domain next to the one on screen, showing the invariants that differ. When all agree, it says that this does not make two graphs the same, and points to the isomorphism test. Pins last until the page is closed.
- **7.3 Sweeps** (`lib/sweep.ts`, `components/explore/SweepPanel.tsx`). An input with `{t}` in it, computed for up to 40 values: a line chart with a readout, playback, and a table of the values. For graphs, graph polynomials, knots and varieties. Steps run one after another and wait when the server is busy.
- **7.4 Oracle v2** (`mathcore/oracle/laws.py`). Columns are scaled, each equation is found on 70% of the batch and tested on the other 30%, and survivors are checked against all 1,252 graphs with up to 7 vertices. The UI says "evidence, not a proof". It used to show "Confidence: 100%" next to every equation, whatever the evidence.
  - The web app runs the oracle as a background job. As a plain request it could time out on a busy machine; the error then hid the batch, and the offered retry drew a new batch instead of asking the oracle again.
- **7.5 Torsion** (`mathcore/smith.py`). Homology over the integers by Smith normal form. The result view shows H₁ as a group, for example ℤ/2 for the projective plane.
- **7.6 Certificates** (`mathcore/graph/certificates.py`, the `certificates` domain). A witness for each of seven yes or no questions, planarity included. A separate checker verifies each one.
  - Found on the way: cutting a vertex's only edge also deleted the vertex, which changed β₀. It now stays, isolated.
- **7.7 Exports** (`mathcore/export.py`, `POST /api/v1/export`). Python, SageMath, Macaulay2 and TikZ, for the domains that declare them.
  - Found by running them: one Greek letter in a vertex label stopped `pdflatex` completely. Labels are now written in plain LaTeX commands; a character LaTeX has no command for appears as its code, such as U+4E2D.
  - A formula that does not depend on x, y or z is refused, as it is in the app.
- **7.8 Guided labs** (`backend/src/mde/labs/`). Five labs with 13 steps, stored as JSON. The server checks the answers and does not send them with the lab. They replace the old curriculum dialog, whose text mixed up λ₁ and λ₂.
- **7.9 Notebook client** (`client/`). Standard library only: compute, run jobs, export, and make or open share links. **Different from the plan:** it is installed from the repository. Publishing to PyPI is the owner's decision, and it needs an account and a name.
- **7.10 Plugins** (`backend/src/mde/domains/external.py`). An installed package adds a domain through the `mde.domains` entry point. A broken plugin is logged and left out. There is no sandbox. `examples/mde-partitions` is a working example.
- **Checks:** 884 mathcore, 397 backend and 135 frontend unit tests, and 38 browser tests in Edge with axe. The exported Python scripts are run by the tests.
  - **Docker:** both images build from a clean checkout, pass CI's smoke test, and pass the same 38 browser tests.
  - **Linux:** every step of CI's Python, frontend and browser jobs passes in Linux containers, the last in Playwright's Chromium on four CPUs. Coverage is 96% (mathcore) and 92% (backend).
  - **Exports:** sample files run in Macaulay2 1.21 and compile in pdflatex. The test suite does not do this; it reads the files back and compares them with the input.
  - **Not checked:** the SageMath exports have not been run. The functions they call were looked up in the source of SageMath 9.5 and 11.0.

---

## 5. Why this order

```
Phase 0  ███                          security + correctness — blocks everything
Phase 1  ███████                      foundation — CI must exist before refactors
Phase 2  ███████████                  mathcore — tests must exist before Phase 3 moves code
Phase 3  ███████████                  plugin contract — the leverage point
Phase 4  ███████                      runtime — safe to do once domains are uniform
Phase 5  ███████████████              frontend — depends on the generated client from 3.4
Phase 6  ███████████                  provenance + ops
Phase 7  ────────────────────────→    capability, now cheap
```

For one developer, reaching the end of Phase 6 takes about ten weeks.

Phases 0 and 1 have to come first, with no exceptions:
- Phase 0 fixes a live remote code execution hole and a false theorem.
- Phase 1 adds the safety net that makes the rest of the work survivable.

**Phase 3 is where the investment starts to pay back.** Until the domain contract is real, every new feature means editing nine files. That cost is why the codebase already has two domain lists that disagree, and session storage that can be written but never read.

It will be tempting to skip Phase 2 and go straight to the plugin contract. Don't. Phase 3 moves a lot of mathematical code. Without Phase 2's known-answer tests and property tests, there is no way to tell whether the move broke anything. As this audit shows, when this codebase breaks, it usually does so silently.
