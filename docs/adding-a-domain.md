# Adding a domain

A *domain* is one kind of mathematical object the engine computes with: graphs, knots, surfaces, and so on.
Each domain is declared once, as a `DomainPlugin`. The engine derives everything else from that declaration:

- the route `POST /api/v1/domains/{id}`, and the domain's old path if it had one;
- the manifest at `GET /api/v1/domains/{id}`: input and result JSON Schemas, renderer kind, measured cost and
  examples;
- whether responses may be cached;
- the domain's sidebar entry in the web app. With the generic renderer, the domain also gets a form built from
  its input schema and a results table.

The graph polynomials domain (`polynomials`) was added this way, and this guide uses it as the example. Its
files are:

| Layer | File |
|---|---|
| Mathematics | `mathcore/src/mathcore/graph/polynomials.py` |
| Tests of the mathematics | `mathcore/tests/test_polynomials.py` |
| Request and response models | `backend/src/mde/models/polynomials.py` |
| Plugin | `backend/src/mde/domains/polynomials.py` |
| Registration | one line in `backend/src/mde/domains/registry.py` |

It needed no frontend code.

## 1. Write the mathematics in mathcore

mathcore is a library with no web framework in it. An import-linter contract and a CI job that installs mathcore
on its own enforce this. Your public function returns a `Result` from `mathcore.provenance`:

```python
@timed
def graph_polynomials(G: nx.Graph) -> Result[dict[str, Any]]:
    ...
    if n > MAX_VERTICES:
        return skipped(provenance, f"Graph polynomials are limited to {MAX_VERTICES} vertices ...")
    ...
    return Result(value, provenance, status, note)
```

Follow the same rules as the rest of mathcore:

- **Input the user can fix raises `ValueError`** with a message written for them. The API turns it into HTTP 400
  with the message intact.
- **Input over a budget returns `skipped(...)`**, and the note names the limit. Never return a partial guess.
  If only part of the value is over budget, return status `PARTIAL` and say in the note which part is missing.
  The polynomials domain does this when a block is too large for the chromatic polynomial.
- **The provenance is honest.** Give the algorithm precisely enough to reproduce it, and state its exactness:
  `EXACT`, `NUMERIC` (with an error bound if you know one) or `HEURISTIC`. Give the complexity, and the libraries
  the value depends on.
- **Anything else that goes wrong raises.** The API reports it as an internal error with a reference id and logs
  the details.

Then register the function where the test suite checks every computation:

- `mathcore/tests/test_provenance.py`: add your function to `ENTRY_POINTS` with a tiny valid input. A test lists
  every public function that returns a `Result` and fails if one is missing.
- `mathcore/src/mathcore/calibrate.py`: add a `Benchmark` that times the worst realistic input at five sizes up to
  your hard limit. Run `uv run python -m mathcore.calibrate --only <key>` and paste the printed measurements into a
  `_model(...)` entry in `mathcore/src/mathcore/limits.py`.
- `mathcore/tests/test_limits.py`: map the cost model to the constant your module enforces in `ENFORCED_LIMITS`.
  Add one case just above the limit (`ABOVE_THE_LIMIT`) and one exactly at it (`AT_THE_LIMIT`).

At its hard limit, every algorithm must finish within a few seconds on the reference machine. The polynomials
domain measured 2.5 s at 60 vertices.

Test the mathematics against answers that do not come from your code. Use closed forms (Cayley's nⁿ⁻²
spanning trees of Kₙ), published values (the Petersen graph's chromatic polynomial) and independent computations.
For example, a Hypothesis property checks the chromatic polynomial against brute-force colouring counts. The
suite's branch-coverage floor is 90%.

## 2. Define the request and response models

In `backend/src/mde/models/<domain>.py`, write Pydantic models with a `description` on every field. The
descriptions appear in the OpenAPI document, the manifest and the generic results table. Bound every input
(`max_length`, `ge`/`le`) so that a request cannot ask for more than the budget allows. Return integers that can
exceed 2⁵³ as decimal strings, because JavaScript numbers lose precision above that.

## 3. Declare the plugin

Create `backend/src/mde/domains/<domain>.py`:

```python
def compute(payload: PolynomialsRequest) -> PolynomialsResponse:
    graph = parse_graph(payload.input_type, payload.raw_data)
    result = graph_polynomials(graph)
    return PolynomialsResponse(**result.unwrap(), status=..., note=result.note)


PLUGIN = DomainPlugin(
    id="polynomials",
    name="Graph Polynomials",
    summary="Exact characteristic, Laplacian and chromatic polynomials, spanning trees and chromatic number.",
    category="Algebraic Graph Theory",
    input_model=PolynomialsRequest,
    result_model=PolynomialsResponse,
    compute=compute,
    renderer="invariants-table",
    docs="...",
    cost_model="graph.polynomials",
    complete=lambda result: result.status == "ok",
    examples=({"input_type": "formula", "raw_data": "C_7"}, ...),
    workspace=Workspace(label="Graph Polynomials", subtitle="Exact Algebraic Invariants",
                        icon="℘", color="#9B72CF", order=90),
)
```

`compute` receives the validated request model and returns the response model. It keeps the HTTP layer thin:
it parses input, calls mathcore and shapes the result. `Result.unwrap()` raises `ValueError` with the note when
nothing was computed, so an over-budget input becomes a 400 that explains the limit.

`compute` runs in a worker process (`mde.runtime`), not in the web server. A request may take at most
`MDE_REQUEST_TIMEOUT_SEC` (504 beyond it) and a job `MDE_JOB_TIMEOUT_SEC`; past the limit the worker is killed,
so `compute` needs no time checks of its own. Three rules follow:

- `compute` must be a **module-level function**: it is sent to the worker by name, so a lambda or a closure fails.
- The input and result models must pickle. Pydantic models of plain fields do.
- Monkeypatching in tests does not reach worker processes. The test suite therefore runs computations on threads
  (`MDE_WORKERS=0`, set in `backend/tests/conftest.py`); `tests/test_runtime.py` runs every domain's first example
  through real workers.

The fields of `DomainPlugin`:

| Field | Meaning |
|---|---|
| `id` | 2–40 lowercase letters, digits or hyphens. It becomes part of the URL, so do not change it once published |
| `name`, `summary`, `docs`, `category` | Shown in `/docs`, in the manifest and in the web app |
| `input_model`, `result_model` | The Pydantic models from step 2 |
| `compute` | `input_model -> result_model`; raises `ValueError` for input the user can fix |
| `renderer` | How the web app draws the result. `invariants-table` works for any result model; the others are bespoke views (see step 5) |
| `cost_model` | Key of your entry in `mathcore.limits.COST_MODELS`, or `None` if no single algorithm dominates |
| `examples` | Valid request bodies. They are validated against `input_model` at registration, offered as one-click examples in the web app, and run by the test suite |
| `legacy_path` | Only for domains that existed before `/api/v1` |
| `cacheable` | `False` for sampled results (the `batch` domain). Deterministic results are cached, keyed by the validated input |
| `complete` | `result -> bool`: whether a result is complete. Partial, skipped or timed-out results are served but never cached, so a later request computes them again. `None` (the default) means always complete |
| `version` | Algorithm version, part of the cache key. Bump it when the same input starts giving a different result |
| `exports` | Format (`python`, `sage`, `macaulay2` or `tikz`) → function writing a validated input as a program that rebuilds the object there. Offered in the web app and at `POST /api/v1/export`. `GRAPH_EXPORTS` in `mde/domains/graph_exports.py` works for any domain whose input is one graph |
| `workspace` | The sidebar entry; `order` sets its position. `None` for domains used only inside other views, such as `oracle` and `ricci` |

Registration checks that ids and legacy paths are unique, that the cost model exists and that the examples
validate. If any check fails, the app does not start.

## 4. Register it

Add `polynomials.PLUGIN` to `BUILTIN_PLUGINS` in `backend/src/mde/domains/registry.py`. Then regenerate the
OpenAPI document and the frontend types, and commit both. CI fails if either is stale:

```bash
cd math-discovery-engine/backend && uv run python -m mde.openapi ../frontend/lib/generated/openapi.json
cd ../frontend && npm run generate:api
```

`backend/tests/test_domain_contract.py` now covers the new domain without changes. It runs every example through
the route, validates the response against the result model, and checks the manifest, the OpenAPI operation and
the cache policy. Add tests for the domain's own behaviour next to it: known answers through the API, the 400
for an over-budget input, and the partial case if there is one.

## 5. The web app

With `renderer="invariants-table"` there is nothing to do. The web app reads `GET /api/v1/domains` and adds the
domain to the sidebar. It builds the input form from the input schema: selects for enums, bounded number inputs,
text areas for long strings, and JSON for arrays and objects. The results are shown as a table labelled from the
result schema. Objects with `coefficients` and `factored_latex` are shown as factored polynomials.

A bespoke view takes more work:

1. Add a renderer kind to `RendererKind` in `backend/src/mde/domains/contract.py`, and to `BESPOKE_RENDERERS`
   in `frontend/types/domain.ts`.
2. Give it a result slot: `slotFor` and the `Results` type in `frontend/state/workbench.ts`. If it has inputs of
   its own, add a slice to `Inputs` there too, with a default in `initialState`.
3. Register it in `FEATURES` in `frontend/components/workbench/registry.tsx`. The entry holds the input panel's
   title and hint, the compute button's labels, the `Input` component, and `request`, which turns the state into
   the request body (throw an `Error` with a helpful message when the input is incomplete). `app/page.tsx` needs no
   change: it looks the selected domain's renderer up there.
4. Draw the result in `components/Microscope.tsx`. Pass 3D views stable props (`useMemo` for anything derived), or
   the scene is rebuilt on every keystroke. To let people compare results, list the invariants for your renderer in
   `frontend/lib/facts.ts`; to offer sweeps, add a preset in `frontend/lib/sweep.ts`. Give every control a label, and keep text at 4.5:1 contrast or more
   against its background.
5. Add the domain to `DOMAINS` in `frontend/e2e/smoke.spec.ts`. The smoke test computes its default input in a
   browser and runs axe on the page.

## 6. As a separate package

A domain does not have to live in this repository. Any package installed next to the engine can add one: write the
same `DomainPlugin`, and name it in an entry point of the group `mde.domains`.

```toml
[project.entry-points."mde.domains"]
partitions = "mde_partitions:PLUGIN"
```

`math-discovery-engine/examples/mde-partitions` is a complete example in one file, with instructions for trying it.
The entry point may also name a list of plugins. They are registered after the built-in domains, with these rules:

- **A broken plugin does not stop the server.** A package that cannot be imported, an id that is already taken, or a
  plugin that breaks the contract is logged with its traceback and left out.
- **`legacy_path` must stay unset.** Those paths belong to the engine's own old routes.
- **`compute` must be a module-level function**, as for built-in domains. This is checked at registration.
- **Use the `invariants-table` renderer**, unless the domain's result has exactly the shape of a bespoke view.
- **There is no sandbox.** A plugin runs with the server's rights, so install only packages you trust. The time limit
  still applies to its computations. `MDE_PLUGINS=false` ignores every plugin.

The committed OpenAPI document lists the built-in domains only; a running server's `/docs` lists its plugins too.

## Checklist

- [ ] mathcore function returns `Result`, raises `ValueError` for bad input, skips over budget, with honest provenance
- [ ] Tests against independent answers; added to `ENTRY_POINTS`; benchmark, cost model and limit cases added
- [ ] Request and response models, every field described and bounded
- [ ] Plugin module with examples, a module-level `compute`, and `complete` if results can be partial; added to `BUILTIN_PLUGINS`
- [ ] OpenAPI document and TypeScript types regenerated and committed
- [ ] A bespoke view: registered in `registry.tsx`, added to the e2e smoke test, and passes axe
- [ ] `uv run ruff check`, `uv run mypy`, both test suites, `lint-imports`, and `npm run check:api`, `typecheck`, `lint`, `test`, `build`, `test:e2e`
