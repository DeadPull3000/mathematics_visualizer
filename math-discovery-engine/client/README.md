# mde-client

Use a running engine from a notebook or a script. It needs only the Python standard library.

```bash
pip install ./math-discovery-engine/client     # from the repository root; it is not on PyPI
```

```python
from mde_client import Engine

engine = Engine()                      # http://127.0.0.1:8000
engine.domains()                       # a table of what it can compute

c6 = engine.compute("graph", input_type="formula", raw_data="C_6")
c6                                     # a table, with how exact each result is
c6["topology"]["betti_numbers"]        # [1, 1, 0]
c6.provenance["algorithm"]

print(c6.export("sage"))               # the same graph as a SageMath script
c6.link()                              # opens it in the web app
engine.open("http://localhost:3000/#s=1.…")   # computes a link someone sent you
```

A NetworkX graph can be passed directly, isolated vertices included:

```python
import networkx as nx
engine.compute("certificates", nx.petersen_graph())
```

Computations that take longer than the server's request limit raise `EngineError` with status 504. Pass
`as_job=True` to run them in the background instead; the call waits for the result.
