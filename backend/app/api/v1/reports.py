from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.api.dependencies import current_user, get_db, request_id
from app.core.settings import Settings, get_settings
from app.db.models import User
from app.services import evaluation, reports

router = APIRouter(tags=["reports"])


@router.get("/cases/{case_id}/runs/{run_id}/report", response_model=dict[str, Any])
def get_report(case_id: str, run_id: str, format: Literal["json", "html"] = "json",
               user: User = Depends(current_user), db: Session = Depends(get_db),
               rid: str = Depends(request_id)):
    report = reports.build_report(db, user, case_id, run_id, rid)
    if format == "html":
        return HTMLResponse(reports.render_html(report), headers={
            "Content-Disposition": f'attachment; filename="sentinelmesh-{run_id}.html"',
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})
    return report


@router.get("/evaluation/results", response_model=dict[str, Any], tags=["evaluation"])
def evaluation_results(split: Literal["development", "test"] = "test",
                       _: User = Depends(current_user),
                       settings: Settings = Depends(get_settings)):
    path = settings.evaluation_dataset or str(evaluation.default_dataset_path())
    return evaluation.run_evaluation(path, split)
