"""Pydantic response & request schemas for DerwiGo FastAPI backend."""

from __future__ import annotations

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    database: str
