<picture>
  <source media="(prefers-reduced-motion: no-preference)" srcset="./project-scan.gif">
  <img src="./project-static.png" width="1056" alt="Mathematical Discovery Engine ASCII project diagram">
</picture>

Explore graph spectra, persistence barcodes and surface meshes in an interactive mathematical workbench.

# Visual Mathematical Discovery Engine

[![CI](https://github.com/DeadPull3000/mathematics_visualizer/actions/workflows/ci.yml/badge.svg)](https://github.com/DeadPull3000/mathematics_visualizer/actions/workflows/ci.yml)

> Discover new theorems by visualising the latent structure of mathematical objects.

You give the engine a mathematical object: a graph, a knot, a surface, a polynomial, a Boolean formula or a point cloud. A Python backend computes its invariants, and a Next.js frontend draws the structure in 3D. When a value can't be computed exactly within the time and size limits, the app says so instead of showing a number.

---

## What it computes

| Domain | Input | Results |
|---|---|---|
| Graph topology | Formula (`C_6`, `K_5`, `ER_50_0.1`…), edge list or node-link JSON | Laplacian spectrum, Fiedler vector, heat-kernel signature, Betti numbers of the clique complex with H₁ generators, planarity, graph family, structural saliency |
| Graph frontiers | Graph, or a polynomial in x and y | Ihara zeta function with Bass's determinant and a Ramanujan check, Ollivier–Ricci edge curvature, tropical curves (Newton polygon, genus) |
| Knots | Torus knot `T_p_q`, with gcd(p, q) = 1 | 3D embedding, crossing number, Alexander polynomial, Seifert genus, bridge index |
| Manifolds | Sphere, torus or a custom parametric surface | Mesh, Euler characteristic, discrete Gaussian and mean curvature, Laplacian harmonics |
| Algebraic varieties | Implicit surface f(x, y, z) = 0 | Isosurface, and the exact singular points from a Gröbner basis when the degree is small enough |
| Boolean circuits | Formula using NOT, AND, XOR, OR | Circuit graph, depth, gate count, fan-in, critical path |
| Topological data analysis | Noisy point cloud sampled from a shape | H₀ and H₁ persistence barcodes (Ripser) |
| Weisfeiler–Lehman | Two graphs | 1-WL colour refinement, and an exact isomorphism verdict (VF2++) |
| Graph polynomials | Graph | Exact characteristic, Laplacian and chromatic polynomials over the integers, factored; spanning-tree count; chromatic number |
| Batches and the oracle | Random graphs, optionally streamed | Invariants for each graph, then a search for equations between them. Each is found on part of the batch, tested on the rest, and checked against every graph with up to 7 vertices |
| Certificates | Graph | A checkable proof for each yes or no answer: a spanning tree, an odd cycle, an Euler circuit, a Kuratowski subdivision… |
| GNN playground | Graph | GCN, GAT and GraphSAGE message passing with gradient saliency (untrained, fixed seed) |

In the web app you can also:

- **draw a graph** by mouse or keyboard, and see its invariants change as you draw;
- **compare** up to four results of one domain, and see which invariants tell them apart;
- **sweep a parameter**, for example `C_{t}` for t from 3 to 20, and plot or play back an invariant along it;
- **export** a graph or polynomial as a Python, SageMath or Macaulay2 script, or as a TikZ picture;
- work through five **guided labs** that check your answers.

Every domain also has written commentary (`/api/v1/narrate`), and results can be saved to sessions in SQLite or shared as a link. Both keep the input and the random seed, and compute the result again when opened. Under each result, the app says how it was computed: exact, numerical (with an error bound when one is known) or heuristic, by which algorithm and with which library versions.

---

## Quick start

You need [uv](https://docs.astral.sh/uv/) (it installs Python 3.13 if you don't have it) and Node.js 22. Node 20.19 or newer also works.

**Backend**

```bash
cd math-discovery-engine
uv sync                                    # one .venv for the API and mathcore, from uv.lock
uv run uvicorn mde.app:app --reload        # http://127.0.0.1:8000, docs at /docs
```

**Frontend**, in a second terminal:

```bash
cd math-discovery-engine/frontend
npm ci
npm run dev                                # http://localhost:3000
```

**Or both in Docker:**

```bash
cd math-discovery-engine
docker compose up --build                  # frontend :3000, backend :8000
```

The backend image is about 2 GB. PyTorch accounts for 750 MB of that, even as the CPU-only build.

---

## Configuration

| Where | File to copy | What it sets |
|---|---|---|
| Backend | `backend/.env.example` → `backend/.env` | `MDE_*` variables: host, port, log level, allowed CORS origins, data directory, engine limits. Each one can also be set in the environment. |
| Frontend | `frontend/.env.example` → `frontend/.env.local` | `NEXT_PUBLIC_API_URL`. Next.js inlines it at build time, so rebuild after changing it. |
| Docker Compose | `.env.example` → `.env` | The API URL baked into the frontend image, and the origins the backend accepts |

The backend refuses to start if a setting is invalid, for example `MDE_PORT=0`.

Computations run in worker processes, not in the web server. The main settings:

| Setting | Default | Meaning |
|---|---|---|
| `MDE_WORKERS` | 2 | Worker processes. `0` runs computations on threads in the server instead, with no isolation and no hard time limit; the test suite uses it |
| `MDE_REQUEST_TIMEOUT_SEC` | 15 | A computation requested directly is stopped after this long: HTTP 504 |
| `MDE_JOB_TIMEOUT_SEC` | 120 | The same for background jobs |
| `MDE_MAX_QUEUE` | 32 | Requests that may wait for a busy worker; beyond that, HTTP 503 with `Retry-After` |
| `MDE_CACHE_MAX_BYTES` | 256 MiB | Memory for cached results; `MDE_CACHE_MAX_ENTRY_BYTES` (8 MiB) caps one result |
| `MDE_MAX_BODY_BYTES` | 4 MiB | Larger request bodies get HTTP 413 |
| `MDE_RATE_LIMIT_PER_MINUTE`, `MDE_RATE_LIMIT_BURST` | 240, 60 | Requests per client address; beyond them, HTTP 429 with `Retry-After`. `0` turns the limit off |
| `MDE_LOG_FORMAT` | text | `json` writes one JSON object per line. Every line carries the request's id, which is also in the `X-Request-ID` response header |
| `MDE_METRICS` | true | Prometheus counters at `GET /metrics`. Turn them off, or block the path at the proxy, if the API is public |
| `MDE_OTEL_ENDPOINT` | unset | OTLP/HTTP URL for OpenTelemetry traces; needs `uv sync --extra otel` |
| `MDE_PLUGINS` | true | Load the domains that other installed packages add. They run with the server's rights, so install only packages you trust |
| `MDE_MAX_SESSIONS`, `MDE_MAX_EXPLORATIONS` | 200, 500 | Sessions per workspace and saved results per session; beyond them, HTTP 409 |

Each worker imports every domain's libraries (torch included) before it takes work, which takes a few
seconds, or up to half a minute on a busy machine. The server answers at once; computations wait for the
first ready worker. A worker that runs past its time limit, or whose job is cancelled, is killed and
replaced in the background.

The rate limit counts per client address. Behind a reverse proxy every request comes from the proxy, so
start uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy address>` there, or the whole site shares
one allowance.

`MDE_BLAS_THREADS` (default 1) caps the NumPy and SciPy thread pools. Leave it at 1. Their defaults start one thread per CPU in each of two pools, and on many-core machines that made large eigendecompositions up to a hundred times slower.

---

## Using it from Python

**With a running engine**, `math-discovery-engine/client` is a small client for notebooks and scripts. It needs only the
standard library, and its links open in the web app. It is not on PyPI; install it from this repository:

```python
# pip install ./math-discovery-engine/client
from mde_client import Engine

c6 = Engine().compute("graph", input_type="formula", raw_data="C_6")
c6["topology"]["betti_numbers"]        # [1, 1, 0]
print(c6.export("sage"))
```

**Without the app**, the computations live in `mathcore`, a Python library with no web framework and no I/O. The app uses it, and you can use it directly, for example from a notebook:

```python
import networkx as nx
from mathcore.graph.homology import compute_simplicial_homology

result = compute_simplicial_homology(nx.petersen_graph())
result.value["betti_numbers"]     # [1, 6, 0]
result.value["torsion"]           # [[], [], []]: none. The projective plane would have [[], [2], []]
result.provenance.parts["betti_numbers"].exactness   # Exactness.EXACT
```

Every computation returns a `Result`. Besides the value, it holds the algorithm, whether the value is exact, numerical (with an error bound when one is known) or heuristic, the library versions, the random seed and the running time. An input over a computation's budget gives a `SKIPPED` result with a note, not an error and not a guess. `mathcore.limits` has measured cost models: `estimate_seconds("graph.spectral", 500)` and `max_input_for("frontiers.ricci", 1.0)` both answer from timings on a reference machine.

To install it alone, without FastAPI or pydantic: `uv sync --package mathcore` (add `--extra gnn` for the PyTorch playground).

---

## API

The interactive reference is at `/docs` once the backend is running. Every domain is described by one
plugin in `backend/src/mde/domains/`, and its route, manifest and cache policy are generated from it:

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/domains` | Every domain's manifest: input and result JSON Schemas, renderer kind, measured cost, examples |
| `GET /api/v1/domains/{id}` | One manifest |
| `POST /api/v1/domains/{id}` | Compute. Ids: `graph`, `surface`, `knot`, `circuit`, `variety`, `batch`, `tda`, `isomorphism`, `polynomials`, `oracle`, `gnn`, `ihara`, `ricci`, `tropical`, `certificates` |
| `POST /api/v1/jobs` | Start a computation in the background (`{"domain": id, "input": body}`): 202 with the job |
| `GET /api/v1/jobs/{id}`, `GET /api/v1/jobs/{id}/events`, `DELETE /api/v1/jobs/{id}` | Poll a job, follow it (Server-Sent Events), cancel it |
| `GET /api/v1/stream-batch` | A random batch, streamed sample by sample (Server-Sent Events). Give `seed` to reproduce one; a client that reconnects with `Last-Event-ID` continues where it stopped |
| `GET /api/v1/runtime` | Worker pool and job counters |
| `POST /api/v1/narrate` | Commentary on a result |
| `POST /api/v1/export` | A domain's input as a `python`, `sage`, `macaulay2` or `tikz` program. Each manifest lists the formats its domain has |
| `GET /api/v1/labs`, `POST /api/v1/labs/{lab}/steps/{step}/answer` | The guided labs, without their answers; check an answer |
| `/api/v1/sessions…` | Saved sessions. They belong to the `X-Workspace-Key` header, a random string of 32 to 128 characters that the web app makes once per browser; writing without one gets 401 |
| `/api/v1/cache/…`, `GET /health`, `/health/live`, `/health/ready`, `/metrics` | Cache, liveness, readiness (503 until a worker can compute), Prometheus counters |

Input the user can fix gets HTTP 400 with the reason; an invalid request body gets 422. A computation that
runs past `MDE_REQUEST_TIMEOUT_SEC` is stopped and gets 504; submit it as a job to allow
`MDE_JOB_TIMEOUT_SEC`. Responses say whether they came from the cache (`X-Cache: HIT` or `MISS`), and
partial results carry `X-Result-Complete: false`. Partial results are never cached. For example:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/domains/polynomials \
  -H 'Content-Type: application/json' \
  -d '{"input_type": "formula", "raw_data": "C_6"}'
```

The paths from before v1 (`/api/process-object`, `/api/frontiers/ricci`, …) still work and return the same
bodies. They are hidden from the schema and send `Deprecation: true` with a `Link` header naming the v1 path.
To add a domain, here or as a package of your own, see [docs/adding-a-domain.md](docs/adding-a-domain.md).

Graph formulas are case-insensitive:

| Formula | Graph |
|---|---|
| `K_n`, `C_n`, `P_n`, `S_n` | Complete, cycle, path, star |
| `B_n_m` | Barbell: two `K_n` joined by a path of `m` vertices |
| `G_n_m` | n × m grid |
| `ER_n_p`, `ER_n_p_seed` | Erdős–Rényi random graph. The seed is 0 unless you give one, so results are reproducible |

Input graphs can have up to 1,000 vertices and 10,000 edges. Exact homology is skipped, and reported as skipped, for clique complexes beyond its budget.

---

## Project layout

```
math-discovery-engine/
├── pyproject.toml           # uv workspace (backend + mathcore), ruff and mypy settings
├── uv.lock                  # every Python dependency, pinned with hashes
├── mathcore/                # the mathematics as a library: no web framework, no I/O
│   ├── src/mathcore/
│   │   ├── provenance.py    # Result[T]: value, exactness, error bound, algorithm, versions, cost
│   │   ├── limits.py        # measured cost models and budgets; `python -m mathcore.calibrate` remeasures
│   │   ├── expressions.py   # safe formula parser: an AST whitelist, never eval
│   │   ├── smith.py         # Smith normal form over the integers, for torsion
│   │   ├── export.py        # Python, SageMath, Macaulay2 and TikZ writers
│   │   ├── graph/           # parsing, spectra, homology, certificates, families, isomorphism, sampling…
│   │   └── knot/ manifold/ variety/ circuit/ tda/ frontiers/ oracle/ gnn/
│   ├── corpus/              # objects with known invariants from the literature, checked in CI
│   └── tests/               # corpus, Hypothesis properties, budgets, provenance contract
├── backend/                 # FastAPI app `mde`: serves mathcore over HTTP
│   ├── src/mde/
│   │   ├── app.py           # application factory: middleware, runtime lifecycle, error handling
│   │   ├── config.py        # settings from MDE_* environment variables
│   │   ├── domains/         # one plugin per domain (contract.py), registered in registry.py
│   │   ├── runtime/         # worker-process pool, time limits, result cache path, background jobs
│   │   ├── middleware.py    # body size and rate limits, timing and deprecation headers
│   │   ├── models/          # request and response schemas
│   │   ├── routes/          # computation routes generated from the registry; jobs, manifests, sessions, cache
│   │   ├── labs/            # the guided labs: one JSON file each, in content/
│   │   ├── services/        # orchestration across several mathcore computations
│   │   └── openapi.py       # writes the OpenAPI document the frontend types are generated from
│   └── tests/
├── client/                  # mde-client: use a running engine from Python
├── examples/mde-partitions/ # a domain in a package of its own
├── frontend/                # Next.js 16 · React 19 · TypeScript · TanStack Query · three.js
│   ├── app/                 # the page and its providers (query client)
│   ├── state/workbench.ts   # the workbench's state: one reducer, one slice per kind of input
│   ├── components/          # viewport, input panels, result views; generic/ for schema-driven domains
│   │   ├── workbench/       # registry.tsx (renderer kind → input, labels, request), graph editor, action bar
│   │   ├── explore/         # comparing results, sweeping a parameter
│   │   └── labs/            # the guided labs
│   ├── hooks/               # useDomains, useCompute (cancellable, retried as a job after a 504), useBatchTools
│   ├── lib/                 # api.ts (client: timeouts, AbortSignal, jobs, streams), generated/ (OpenAPI types)
│   └── e2e/                 # Playwright smoke tests with axe
└── docker-compose.yml
docs/AUDIT-AND-ARCHITECTURE.md   # audit, target architecture and phased plan
```

---

## Development

CI runs these on every pull request, so run them before you push:

```bash
# math-discovery-engine/
uv run ruff check
uv run mypy
(cd backend && uv run pytest --cov)            # fails below 80% coverage
(cd mathcore && uv run pytest --cov)           # fails below 90% coverage
(cd mathcore && uv run lint-imports)           # mathcore must not import the web layer

# frontend/
npm run check:api                              # generated types match lib/generated/openapi.json
npm run typecheck
npm run lint                                   # includes the jsx-a11y recommended rules
npm test                                       # Vitest: state, registry, API client, components
npm run build
npm run test:e2e                               # Playwright: every domain in a browser, with axe checks
```

`npm run test:e2e` starts the backend (`uv run`, after `uv sync`) and the standalone build on ports 8000 and 3000,
unless they are already running, so run `npm run build` first. It uses Playwright's Chromium
(`npx playwright install chromium`); to use a browser you already have, set `PW_CHANNEL`, e.g. `PW_CHANNEL=msedge`.

When you change a request or response model, regenerate the schema and the types, and commit both. CI fails when either is stale:

```bash
(cd backend && uv run python -m mde.openapi ../frontend/lib/generated/openapi.json)
(cd frontend && npm run generate:api)
```

CI also installs mathcore on its own and checks that FastAPI and pydantic are absent, builds both Docker images, and smoke-tests the running stack.

Branches: `main` is stable. Work happens on `feat/*` and `fix/*` branches and is merged through pull requests. Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`.

## Roadmap

The phased plan is in [docs/AUDIT-AND-ARCHITECTURE.md](docs/AUDIT-AND-ARCHITECTURE.md). Phases 0 (security and correctness fixes), 1 (packaging, configuration, CI, Docker), 2 (the standalone, tested `mathcore` library), 3 (one plugin per domain, `/api/v1`, a generated TypeScript client) and 4 (worker processes with hard time limits, background jobs, a bounded result cache, request limits, resumable streams), 5 (the frontend's state, components, accessibility and tests), 6 (provenance, sessions, share links, observability) and 7 (the editor, comparison, sweeps, certificates, torsion, exports, labs, notebook client and plugins) are done. Each phase's outcome in that document lists what was left out or not checked.

## License

[MIT](LICENSE) © 2025 Visual Mathematical Discovery Engine contributors
