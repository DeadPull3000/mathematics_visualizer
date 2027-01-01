# Example plugin: integer partitions

A third-party domain in one file, [`src/mde_partitions.py`](src/mde_partitions.py). To try it, install it into the
engine's environment and start the server:

```bash
cd math-discovery-engine
uv sync
uv pip install -e examples/mde-partitions
cd backend && uv run --no-sync mde-server
```

"Integer Partitions" is then in the web app's sidebar, with a form and a results table, and
`POST /api/v1/domains/partitions` answers. `uv sync` removes the plugin again, which is why the server is started
with `--no-sync`.

A plugin runs with the server's rights. Install only packages you trust, or set `MDE_PLUGINS=false`.

The guide is [docs/adding-a-domain.md](../../../docs/adding-a-domain.md), step 6.
