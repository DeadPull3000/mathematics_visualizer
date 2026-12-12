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
| Batches and the oracle | Random graphs, optionally streamed | Invariants for each graph, then an SVD search for linear and polynomial relations between them |
| GNN playground | Graph | GCN, GAT and GraphSAGE message passing with gradient saliency (untrained, fixed seed) |

Every domain also has written commentary (`/api/narrate`), and explorations can be saved to sessions in SQLite.

---

## Quick start

You need [uv](https://docs.astral.sh/uv/) (it installs Python 3.13 if you don't have it) and Node.js 22. Node 20.19 or newer also works.

**Backend**

```bash
cd math-discovery-engine/backend
uv sync                                    # creates .venv from the locked dependencies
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

---

## API

The interactive reference is at `/docs` once the backend is running. The endpoints are:

| Endpoint | Purpose |
|---|---|
| `POST /api/process-object` | Graph topology |
| `POST /api/frontiers/ihara`, `/ricci`, `/tropical` | Graph frontiers and tropical curves |
| `POST /api/process-knot`, `/process-manifold`, `/process-algebraic`, `/process-circuit`, `/process-tda`, `/process-wl` | The other domains |
| `POST /api/process-batch`, `GET /api/stream-batch`, `POST /api/process-oracle` | Random batches (SSE stream) and law discovery |
| `POST /api/gnn-inspect`, `POST /api/narrate` | GNN playground and commentary |
| `/api/sessions…`, `/api/domains…`, `/api/cache/…`, `GET /health` | Persistence, domain manifests, cache, liveness |

For example:

```bash
curl -X POST http://127.0.0.1:8000/api/process-object \
  -H 'Content-Type: application/json' \
  -d '{"input_type": "formula", "raw_data": "C_6"}'
```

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
├── backend/                 # Python 3.13 · FastAPI · NetworkX · SymPy · SciPy · PyTorch (CPU)
│   ├── pyproject.toml       # dependencies and tool settings; uv.lock pins every version
│   ├── src/mde/
│   │   ├── app.py           # application factory: CORS, cache, error handling
│   │   ├── config.py        # settings from MDE_* environment variables
│   │   ├── expressions.py   # safe formula parser: an AST whitelist, never eval
│   │   ├── models/          # request and response schemas, one module per domain
│   │   ├── routes/          # HTTP endpoints, one module per domain
│   │   └── services/        # the mathematics, one module per domain
│   └── tests/
├── frontend/                # Next.js 16 · React 19 · TypeScript · three.js
│   ├── app/                 # the page
│   ├── components/          # viewport, input panels, result views
│   └── lib/api.ts           # typed API client
└── docker-compose.yml
docs/AUDIT-AND-ARCHITECTURE.md   # audit, target architecture and phased plan
```

---

## Development

CI runs these on every pull request, so run them before you push:

```bash
# backend/
uv run ruff check
uv run mypy
uv run pytest --cov            # fails below 80% coverage

# frontend/
npm run typecheck
npm run lint
npm run build
```

CI also builds both Docker images and smoke-tests the running stack.

Branches: `main` is stable. Work happens on `feat/*` and `fix/*` branches and is merged through pull requests. Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`.

## Roadmap

The phased plan is in [docs/AUDIT-AND-ARCHITECTURE.md](docs/AUDIT-AND-ARCHITECTURE.md). Phase 0 (security and correctness fixes) and Phase 1 (packaging, configuration, CI, Docker) are done. Next comes Phase 2: moving the mathematics into a standalone, fully tested library.

## License

[MIT](LICENSE) © 2025 Visual Mathematical Discovery Engine contributors
