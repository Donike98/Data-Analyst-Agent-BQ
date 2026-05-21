from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ChatQueryRequest(BaseModel):
    question: str = Field(min_length=1)
    thread_id: str | None = None
    save_report: bool = False


class ChatQueryResponse(BaseModel):
    trace_id: str
    thread_id: str
    intent: str
    outcome: str
    latency_ms: float
    answer: str
    saved_report_id: int | None = None


class MessageResponse(BaseModel):
    role: str
    content: str
    trace_id: str
    created_at: datetime


class SessionResponse(BaseModel):
    thread_id: str
    messages: list[MessageResponse]


class SaveReportRequest(BaseModel):
    thread_id: str
    title: str | None = None
    body: str
    question: str | None = None
    trace_id: str | None = None


class ReportResponse(BaseModel):
    id: int
    title: str
    body: str
    trace_id: str
    created_at: datetime


class DeletePreviewRequest(BaseModel):
    query_text: str = Field(min_length=1)


class DeletePreviewResponse(BaseModel):
    confirmation_token: str
    expires_at: datetime
    matched_count: int
    matched_reports: list[ReportResponse]


class DeleteConfirmRequest(BaseModel):
    confirmation_token: str = Field(min_length=1)


class DeleteConfirmResponse(BaseModel):
    deleted_count: int
    query_text: str


class HealthResponse(BaseModel):
    status: str
    database: str = "unknown"
    redis: str = "unknown"
    golden_bucket_mode: str = ""
    learning_loop: dict | None = None
