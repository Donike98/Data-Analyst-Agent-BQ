from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from src.api.deps import get_user_id
from src.api.schemas import (
    DeleteConfirmRequest,
    DeleteConfirmResponse,
    DeletePreviewRequest,
    DeletePreviewResponse,
    ReportResponse,
    SaveReportRequest,
)
from src.safety.intent import extract_delete_report_query
from src.storage.db import get_db
from src.storage.repository import (
    create_report,
    create_delete_confirmation,
    ensure_thread,
    execute_delete_confirmation,
    get_report,
    list_reports,
)

router = APIRouter(prefix="/v1/reports", tags=["reports"])


@router.post("/save", response_model=ReportResponse)
def save_report(
    payload: SaveReportRequest,
    db: Session = Depends(get_db),
    user_id: str = Depends(get_user_id),
) -> ReportResponse:
    ensure_thread(db, payload.thread_id, user_id)
    report = create_report(
        db,
        user_id=user_id,
        thread_id=payload.thread_id,
        title=(payload.title or payload.question or "Saved report")[:255],
        body=payload.body,
        trace_id=payload.trace_id or "",
        question=payload.question or "",
    )
    db.commit()
    return ReportResponse(
        id=report.id,
        title=report.title,
        body=report.body,
        trace_id=report.trace_id,
        created_at=report.created_at,
    )


@router.get("", response_model=list[ReportResponse])
def get_reports(
    db: Session = Depends(get_db),
    user_id: str = Depends(get_user_id),
) -> list[ReportResponse]:
    reports = list_reports(db, user_id=user_id)
    return [
        ReportResponse(
            id=report.id,
            title=report.title,
            body=report.body,
            trace_id=report.trace_id,
            created_at=report.created_at,
        )
        for report in reports
    ]


@router.get("/{report_id}", response_model=ReportResponse)
def fetch_report(
    report_id: int,
    db: Session = Depends(get_db),
    user_id: str = Depends(get_user_id),
) -> ReportResponse:
    report = get_report(db, report_id=report_id, user_id=user_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    return ReportResponse(
        id=report.id,
        title=report.title,
        body=report.body,
        trace_id=report.trace_id,
        created_at=report.created_at,
    )


@router.post("/delete-preview", response_model=DeletePreviewResponse)
def delete_preview(
    payload: DeletePreviewRequest,
    db: Session = Depends(get_db),
    user_id: str = Depends(get_user_id),
) -> DeletePreviewResponse:
    parsed = extract_delete_report_query(payload.query_text) or payload.query_text
    confirmation, reports = create_delete_confirmation(db, user_id=user_id, query_text=parsed)
    db.commit()
    return DeletePreviewResponse(
        confirmation_token=confirmation.token,
        expires_at=confirmation.expires_at,
        matched_count=len(reports),
        matched_reports=[
            ReportResponse(
                id=report.id,
                title=report.title,
                body=report.body,
                trace_id=report.trace_id,
                created_at=report.created_at,
            )
            for report in reports
        ],
    )


@router.post("/delete-confirm", response_model=DeleteConfirmResponse)
def delete_confirm(
    payload: DeleteConfirmRequest,
    db: Session = Depends(get_db),
    user_id: str = Depends(get_user_id),
) -> DeleteConfirmResponse:
    try:
        deleted_count, query_text = execute_delete_confirmation(
            db,
            user_id=user_id,
            token=payload.confirmation_token,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    return DeleteConfirmResponse(deleted_count=deleted_count, query_text=query_text)
