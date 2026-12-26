"""
Write the API's OpenAPI schema to a file, for the generated TypeScript client.

    uv run python -m mde.openapi ../frontend/lib/generated/openapi.json

The document covers the built-in domains only, whatever plugins are installed.
The output is deterministic (sorted keys, fixed indentation), so CI can
regenerate it and fail when the committed copy has drifted.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any


def schema() -> dict[str, Any]:
    os.environ["MDE_PLUGINS"] = "false"  # read when mde.config is first imported, below
    from mde.app import app

    return app.openapi()


def render() -> str:
    return json.dumps(schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    target = Path(argv[0])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render(), encoding="utf-8", newline="\n")
    print(f"OpenAPI schema written to {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
