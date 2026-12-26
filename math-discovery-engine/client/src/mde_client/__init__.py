"""
Notebook client for the Visual Mathematical Discovery Engine
============================================================
Talks to a running engine over HTTP, using only the standard library::

    from mde_client import Engine
    engine = Engine()
    engine.compute("graph", input_type="formula", raw_data="C_6")

Results behave like the JSON object the server returned, and show themselves
as a table in Jupyter.
"""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request
import zlib
from collections.abc import Iterator, Mapping
from html import escape
from numbers import Integral
from typing import Any
from urllib.parse import quote, urlsplit

__all__ = ["Domains", "Engine", "EngineError", "Result"]
__version__ = "0.1.0"

_SHARE_PREFIX = "s=1."
_MAX_SHARED_BYTES = 1_000_000  # the web app's own limit: a small link can decompress to gigabytes
_MAX_LINK_CHARS = 16_000  # longer links are cut off by some chat and mail programs, so the web app refuses them
_MAX_ROWS = 60


class EngineError(RuntimeError):
    """The engine refused or failed. ``status`` is the HTTP status, 0 when it could not be reached."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _graph_input(graph: Any) -> dict[str, str]:
    """A NetworkX graph as the engine's JSON input."""
    if graph.is_directed() or graph.is_multigraph():
        raise ValueError("The engine computes with simple undirected graphs: convert this one with nx.Graph(G) first.")
    labels = [_label(v) for v in graph.nodes()]
    if len(set(labels)) != len(labels):
        raise ValueError("Two vertices of this graph have the same text, so the engine could not tell them apart.")
    data = {
        "directed": False,
        "multigraph": False,
        "graph": {},
        "nodes": [{"id": label} for label in labels],
        "links": [{"source": _label(u), "target": _label(v)} for u, v in graph.edges()],
    }
    return {"input_type": "json", "raw_data": json.dumps(data)}


def _label(vertex: Any) -> int | str:
    return int(vertex) if isinstance(vertex, Integral) and not isinstance(vertex, bool) else str(vertex)


def _encode_link(domain: str, request: Mapping[str, Any]) -> str:
    raw = json.dumps({"d": domain, "r": request}, separators=(",", ":"), ensure_ascii=False).encode()
    deflate = zlib.compressobj(9, zlib.DEFLATED, -15)
    link = _SHARE_PREFIX + base64.urlsafe_b64encode(deflate.compress(raw) + deflate.flush()).decode().rstrip("=")
    if len(raw) > _MAX_SHARED_BYTES or len(link) >= _MAX_LINK_CHARS:
        raise ValueError("This input is too large for a link.")
    return link


def _decode_link(link: str) -> tuple[str, dict[str, Any]]:
    fragment = urlsplit(link).fragment or link.lstrip("#")
    try:
        if not fragment.startswith(_SHARE_PREFIX):
            raise ValueError
        packed = fragment.removeprefix(_SHARE_PREFIX)
        inflate = zlib.decompressobj(-15)
        raw = inflate.decompress(base64.urlsafe_b64decode(packed + "=" * (-len(packed) % 4)), _MAX_SHARED_BYTES)
        if not inflate.eof:
            raise ValueError
        view = json.loads(raw)
        domain, request = view["d"], view["r"]
        if not isinstance(domain, str) or not isinstance(request, dict):
            raise ValueError
    except (ValueError, KeyError, TypeError, zlib.error):
        raise ValueError("This is not a complete share link.") from None
    return domain, request


# --- What the engine returns --------------------------------------------------------


def _summary(value: Any) -> str:
    """A value in a few words; long lists by their length."""
    if isinstance(value, list | dict):
        text = json.dumps(value, ensure_ascii=False)
        kind = ("item", "items") if isinstance(value, list) else ("entry", "entries")
        return text if len(text) <= 80 else f"{len(value):,} {kind[len(value) != 1]}"
    text = "—" if value is None else str(value)
    return text if len(text) <= 300 else text[:300] + "…"


def _rows(value: Mapping[str, Any], prefix: str = "") -> Iterator[tuple[str, str]]:
    for key, item in value.items():
        if key == "provenance":
            continue
        name = prefix + key.replace("_", " ")
        if isinstance(item, dict) and not prefix and len(json.dumps(item)) > 80 and all(isinstance(k, str) for k in item):
            yield from _rows(item, f"{name} › ")
        else:
            yield name, _summary(item)


def _table(rows: list[tuple[str, ...]], head: tuple[str, ...]) -> str:
    header = "".join(f'<th style="text-align:left">{escape(h)}</th>' for h in head)
    body = "".join(
        "<tr>" + "".join(f'<td style="text-align:left">{escape(cell)}</td>' for cell in row) + "</tr>" for row in rows
    )
    return f"<table><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table>"


class Result(Mapping[str, Any]):
    """The JSON object a computation returned, together with the request that produced it."""

    def __init__(self, engine: Engine, domain: str, request: dict[str, Any], value: dict[str, Any]) -> None:
        self._engine = engine
        self._value = value
        self.domain = domain
        self._request = request

    def __getitem__(self, key: str) -> Any:
        return self._value[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._value)

    def __len__(self) -> int:
        return len(self._value)

    @property
    def provenance(self) -> dict[str, Any]:
        """The algorithm, exactness, error bound, library versions and seed. Empty if the domain gives none."""
        return self._value.get("provenance") or {}

    @property
    def request(self) -> dict[str, Any]:
        """The request that computes this again: for a sampled result, with the seed the server drew."""
        seed = self.provenance.get("seed")
        return self._request if seed is None else {**self._request, "seed": seed}

    def export(self, format: str) -> str:  # noqa: A002 - the API's name for it
        """The object as a program: "python", "sage", "macaulay2" or "tikz", where the domain offers it."""
        body = {"domain": self.domain, "format": format, "input": self.request}
        return self._engine._call("POST", "/api/v1/export", body)["content"]

    def link(self, web: str = "http://localhost:3000") -> str:
        """A share link that opens this result in the web app at ``web``."""
        return f"{web.rstrip('/')}/#{_encode_link(self.domain, self.request)}"

    def _trust(self) -> str:
        words = {"exact": "Exact", "numeric": "Numeric", "heuristic": "Heuristic"}
        parts = [words.get(self.provenance.get("exactness", ""), ""), self.provenance.get("algorithm", "")]
        if self.provenance.get("status", "ok") != "ok":
            parts.insert(1, "incomplete")
        return " · ".join(p for p in parts if p)

    def __repr__(self) -> str:
        rows = list(_rows(self._value))[:_MAX_ROWS]
        width = max((len(name) for name, _ in rows), default=0)
        return "\n".join([f"<{self.domain}> {self._trust()}".rstrip(), *(f"  {n:<{width}}  {v}" for n, v in rows)])

    def _repr_html_(self) -> str:
        rows: list[tuple[str, ...]] = list(_rows(self._value))
        more = f"<p>and {len(rows) - _MAX_ROWS} more</p>" if len(rows) > _MAX_ROWS else ""
        caption = f"<p><strong>{escape(self.domain)}</strong> {escape(self._trust())}</p>"
        return caption + _table(rows[:_MAX_ROWS], ("Field", "Value")) + more


class Domains(Mapping[str, dict[str, Any]]):
    """The engine's domains by id: each value is a manifest with schemas, examples and measured cost."""

    def __init__(self, manifests: list[dict[str, Any]]) -> None:
        self._manifests = {m["id"]: m for m in manifests}

    def __getitem__(self, key: str) -> dict[str, Any]:
        return self._manifests[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._manifests)

    def __len__(self) -> int:
        return len(self._manifests)

    def __repr__(self) -> str:
        return "\n".join(f"{key:<14} {m['summary']}" for key, m in self._manifests.items())

    def _repr_html_(self) -> str:
        rows: list[tuple[str, ...]] = [
            (key, m["summary"], json.dumps(m["examples"][0], ensure_ascii=False)[:120] if m["examples"] else "")
            for key, m in self._manifests.items()
        ]
        return _table(rows, ("Domain", "Computes", "Example input"))


# --- The engine ---------------------------------------------------------------------


class Engine:
    """A running engine. ``timeout`` is in seconds, for one HTTP request."""

    def __init__(self, url: str = "http://127.0.0.1:8000", timeout: float = 60.0) -> None:
        if urlsplit(url).scheme not in ("http", "https"):
            raise ValueError("The engine's address must start with http:// or https://.")
        self.url = url.rstrip("/")
        self.timeout = timeout

    def _call(self, method: str, path: str, body: Any = None) -> Any:
        request = urllib.request.Request(
            self.url + path,
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as exc:
            raise EngineError(exc.code, _detail(exc)) from None
        except (urllib.error.URLError, TimeoutError) as exc:
            reason = getattr(exc, "reason", exc)
            raise EngineError(0, f"No answer from the engine at {self.url} ({reason}). Is it running?") from None

    def domains(self) -> Domains:
        return Domains(self._call("GET", "/api/v1/domains"))

    def compute(self, domain: str, graph: Any = None, /, *, as_job: bool = False, **request: Any) -> Result:
        """
        Compute one input. Pass the domain's request fields by name, or a NetworkX graph.

        ``as_job`` runs it in the background, with the server's longer time limit, and waits for the result.
        """
        if graph is not None:
            request = {**_graph_input(graph), **request}
        if as_job:
            value = self._run_job(domain, request)
        else:
            value = self._call("POST", f"/api/v1/domains/{quote(domain, safe='')}", request)
        return Result(self, domain, request, value)

    def open(self, link: str) -> Result:
        """Compute what a share link from the web app shows."""
        domain, request = _decode_link(link)
        return Result(self, domain, request, self._call("POST", f"/api/v1/domains/{quote(domain, safe='')}", request))

    def _run_job(self, domain: str, request: dict[str, Any]) -> dict[str, Any]:
        job = self._call("POST", "/api/v1/jobs", {"domain": domain, "input": request})
        path, pause = f"/api/v1/jobs/{job['id']}", 0.1
        try:
            while job["state"] in ("queued", "running"):
                time.sleep(pause)
                pause = min(pause * 1.5, 2.0)
                job = self._call("GET", path)
        except KeyboardInterrupt:
            self._call("DELETE", path)  # do not leave the server working on it
            raise
        if job["state"] != "succeeded":
            error = job.get("error") or {}
            raise EngineError(error.get("status", 500), error.get("detail") or f"The job ended as {job['state']}.")
        return job["result"]

    def __repr__(self) -> str:
        return f"Engine({self.url!r})"


def _detail(error: urllib.error.HTTPError) -> str:
    try:
        detail = json.loads(error.read()).get("detail")
    except (ValueError, AttributeError):
        detail = None
    if isinstance(detail, list):  # FastAPI's validation errors
        detail = "; ".join(f"{'.'.join(map(str, e['loc'][1:]))}: {e['msg']}" for e in detail)
    return detail or f"HTTP {error.code} {error.reason}"
