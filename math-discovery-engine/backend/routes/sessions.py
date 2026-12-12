"""
Session Persistence Router (Phase 5)
====================================
Endpoints for saving, loading, listing, and organizing mathematical exploration sessions.
"""

from __future__ import annotations
import json
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Path, status
from pydantic import BaseModel, Field, field_validator

import storage
from models.limits import MAX_GRAPH_INPUT_CHARS, MAX_SHORT_TEXT

MAX_RESULT_BYTES = 2_000_000
SessionId = Path(..., min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")

router = APIRouter(tags=["Session Persistence"])


class CreateSessionRequest(BaseModel):
    title: str = Field("Untitled Session", max_length=MAX_SHORT_TEXT, description="Human-readable session title")


class SaveExplorationRequest(BaseModel):
    domain: str = Field(..., min_length=1, max_length=MAX_SHORT_TEXT, description="Active domain identifier")
    input_type: str = Field(..., max_length=MAX_SHORT_TEXT, description="Input parsing type")
    raw_data: str = Field(..., max_length=MAX_GRAPH_INPUT_CHARS, description="Input string submitted")
    result_data: Any = Field(..., description="Full mathematical result response dictionary")

    @field_validator("result_data")
    @classmethod
    def _bounded_result(cls, value: Any) -> Any:
        if len(json.dumps(value, default=str)) > MAX_RESULT_BYTES:
            raise ValueError(f"result_data exceeds {MAX_RESULT_BYTES:,} bytes when serialised.")
        return value


@router.get(
    "/api/sessions",
    summary="List all persistent exploration sessions",
    status_code=status.HTTP_200_OK,
)
def list_sessions() -> List[Dict[str, Any]]:
    """Returns all saved exploration sessions sorted by update time."""
    return storage.list_sessions()


@router.post(
    "/api/sessions",
    summary="Create a new exploration session",
    status_code=status.HTTP_201_CREATED,
)
def create_session(payload: CreateSessionRequest) -> Dict[str, Any]:
    """Initializes a new session ledger."""
    return storage.create_session(payload.title)


@router.get(
    "/api/sessions/{session_id}",
    summary="Get session details and all saved mathematical explorations",
    status_code=status.HTTP_200_OK,
)
def get_session(session_id: str = SessionId) -> Dict[str, Any]:
    """Retrieve full session history and results."""
    sess = storage.get_session(session_id)
    if not sess:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session '{session_id}' not found.",
        )
    return sess


@router.post(
    "/api/sessions/{session_id}/explorations",
    summary="Save a mathematical exploration result to a session",
    status_code=status.HTTP_201_CREATED,
)
def save_exploration_to_session(
    payload: SaveExplorationRequest,
    session_id: str = SessionId,
) -> Dict[str, Any]:
    """Records an exploration into the session history."""
    return storage.save_exploration(
        session_id=session_id,
        domain=payload.domain,
        input_type=payload.input_type,
        raw_data=payload.raw_data,
        result_data=payload.result_data,
    )


@router.delete(
    "/api/sessions/{session_id}",
    summary="Delete a session and all associated explorations",
    status_code=status.HTTP_200_OK,
)
def delete_session(session_id: str = SessionId) -> Dict[str, Any]:
    """Deletes the specified session."""
    success = storage.delete_session(session_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session '{session_id}' not found.",
        )
    return {"status": "deleted", "session_id": session_id}
