"""Pydantic models for Mathematical Narrator."""

from __future__ import annotations
from typing import Any, Dict, List
from pydantic import BaseModel, Field

from .limits import MAX_GRAPH_INPUT_CHARS, MAX_SHORT_TEXT, NARRATOR_MAX_KEYS


class NarratorRequest(BaseModel):
    """Payload for generating mathematical narrative commentary."""
    domain: str = Field(..., max_length=MAX_SHORT_TEXT, description="Active mathematical domain")
    invariants: Dict[str, Any] = Field(
        default_factory=dict, max_length=NARRATOR_MAX_KEYS, description="Invariants dictionary computed for the object"
    )
    formula: str = Field("", max_length=MAX_GRAPH_INPUT_CHARS, description="Input formula or raw expression")


class NarratorResponse(BaseModel):
    """Structured narrative commentary explaining the mathematical structure."""
    summary: str = Field(..., description="High-level synopsis of the mathematical object")
    key_insights: List[str] = Field(..., description="Key mathematical insights and properties observed")
    theoretical_connections: List[str] = Field(..., description="Classical theorems and mathematical frameworks that apply")
    open_questions: List[str] = Field(..., description="Thought-provoking questions for mathematical discovery")
