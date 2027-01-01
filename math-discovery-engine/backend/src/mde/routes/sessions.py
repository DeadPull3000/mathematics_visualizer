"""
Saved sessions
==============
Sessions belong to a workspace, identified by the ``X-Workspace-Key`` header: a long random string that the
web app makes once per browser. There are no accounts; whoever has the key has the workspace, like a secret
link. The server stores only its SHA-256.

- Reading without a key shows the shared sessions only (those saved before keys existed).
- Writing without a key is refused (401).
- Another workspace's session answers 404, so its existence is not revealed.

An exploration is saved as the request that made it, validated like a computation request. A sampled domain's
request must carry its seed, or opening it again would show something else.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Path, status
from pydantic import BaseModel, Field, ValidationError

import mathcore
from mde.domains.registry import domain_registry
from mde.models.limits import MAX_SHORT_TEXT
from mde.persistence import store

router = APIRouter(tags=["Sessions"])

MAX_REQUEST_CHARS = 1_000_000
_KEY = re.compile(r"^[A-Za-z0-9_-]{32,128}$")

ItemId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


class SessionInfo(BaseModel):
    id: str
    title: str
    created_at: float
    updated_at: float
    exploration_count: int
    shared: bool = Field(..., description="Saved before workspaces existed: visible to every caller")


class Exploration(BaseModel):
    id: str
    session_id: str
    domain: str
    label: str
    request: dict[str, Any] | None = Field(
        ..., description="The body to POST to the domain to see it again. Null for explorations too old to replay."
    )
    domain_version: str | None = Field(..., description="Version of the domain when this was saved")
    mathcore_version: str | None = Field(..., description="Version of mathcore when this was saved")
    created_at: float


class SessionDetail(SessionInfo):
    explorations: list[Exploration]


class CreateSessionRequest(BaseModel):
    title: str = Field("Untitled Session", max_length=MAX_SHORT_TEXT, description="Human-readable session title")


class SaveExplorationRequest(BaseModel):
    domain: str = Field(..., min_length=1, max_length=MAX_SHORT_TEXT, description="Domain id")
    request: dict[str, Any] = Field(..., description="The domain's input, as sent to compute it")
    label: str = Field("", max_length=MAX_SHORT_TEXT, description="What to call it in lists")


def _workspace(x_workspace_key: Annotated[str | None, Header()] = None) -> str | None:
    if x_workspace_key is None:
        return None
    if not _KEY.match(x_workspace_key):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "X-Workspace-Key must be 32-128 letters, digits, '-' or '_'.")
    return hashlib.sha256(x_workspace_key.encode()).hexdigest()


def _writer(owner: Annotated[str | None, Depends(_workspace)]) -> str:
    if owner is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Saving needs a workspace: send an X-Workspace-Key header.")
    return owner


Reader = Annotated[str | None, Depends(_workspace)]
Writer = Annotated[str, Depends(_writer)]


def _not_found(exc: store.NotFound) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, str(exc))


def _validated(domain: str, request: dict[str, Any]) -> tuple[str, str]:
    """The canonical request as JSON, and the domain's version. 422 when the domain would refuse the request."""
    plugin = domain_registry.get(domain)
    if plugin is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Unknown domain {domain!r}.")
    try:
        payload = plugin.input_model.model_validate(request)
    except ValidationError as exc:
        reasons = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'request'}: {e['msg']}" for e in exc.errors()[:5])
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Not a valid {domain} request: {reasons}") from None
    body = payload.model_dump(mode="json")
    if "seed" in body and body["seed"] is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "This domain samples at random: save the seed from the result's provenance with the request.",
        )
    text = json.dumps(body, separators=(",", ":"), ensure_ascii=False)
    if len(text) > MAX_REQUEST_CHARS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"The request exceeds {MAX_REQUEST_CHARS:,} characters.")
    return text, plugin.version


@router.get("/sessions", summary="List the workspace's sessions")
def list_sessions(owner: Reader) -> list[SessionInfo]:
    return [SessionInfo(**session) for session in store.list_sessions(owner)]


@router.post("/sessions", summary="Create a session", status_code=status.HTTP_201_CREATED)
def create_session(payload: CreateSessionRequest, owner: Writer) -> SessionInfo:
    try:
        return SessionInfo(**store.create_session(owner, payload.title))
    except store.QuotaExceeded as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.get("/sessions/{session_id}", summary="A session and its explorations")
def get_session(session_id: ItemId, owner: Reader) -> SessionDetail:
    try:
        return SessionDetail(**store.get_session(owner, session_id))
    except store.NotFound as exc:
        raise _not_found(exc) from None


@router.delete(
    "/sessions/{session_id}", summary="Delete a session and its explorations",
    status_code=status.HTTP_204_NO_CONTENT, response_model=None,
)
def delete_session(session_id: ItemId, owner: Writer) -> None:
    try:
        store.delete_session(owner, session_id)
    except store.NotFound as exc:
        raise _not_found(exc) from None


@router.post(
    "/sessions/{session_id}/explorations", summary="Save an exploration", status_code=status.HTTP_201_CREATED
)
def save_exploration(session_id: ItemId, payload: SaveExplorationRequest, owner: Writer) -> Exploration:
    request_json, version = _validated(payload.domain, payload.request)
    try:
        saved = store.save_exploration(
            owner, session_id, domain=payload.domain, request_json=request_json, label=payload.label.strip(),
            domain_version=version, mathcore_version=mathcore.__version__,
        )
    except store.NotFound as exc:
        raise _not_found(exc) from None
    except store.QuotaExceeded as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return Exploration(**saved)


@router.delete(
    "/sessions/{session_id}/explorations/{exploration_id}", summary="Delete an exploration",
    status_code=status.HTTP_204_NO_CONTENT, response_model=None,
)
def delete_exploration(session_id: ItemId, exploration_id: ItemId, owner: Writer) -> None:
    try:
        store.delete_exploration(owner, session_id, exploration_id)
    except store.NotFound as exc:
        raise _not_found(exc) from None
