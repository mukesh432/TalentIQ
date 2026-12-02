from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel

from backend.database.connection import get_collection
from backend.database.models import serialize_doc, serialize_docs
from backend.services.pdf_service import generate_interview_pdf, report_studio_service
from backend.utils.security import get_current_user
from backend.utils.validators import validate_object_id
from shared.schemas.evaluation import EvaluationReportOut

router = APIRouter(prefix="/api/feedback", tags=["Feedback & Reports"])


class _StudioGenerateReq(BaseModel):
    report_type: str
    days: Optional[int] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    target_id: Optional[str] = None


@router.get("/studio/catalog")
def get_report_studio_catalog(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return {"categories": report_studio_service.get_catalog(current_user["id"])}


@router.post("/studio/generate", status_code=status.HTTP_201_CREATED)
def generate_studio_report(
    payload: _StudioGenerateReq,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return report_studio_service.create_and_record_report(
            user=current_user,
            report_type=payload.report_type,
            days=payload.days,
            start_date=payload.start_date,
            end_date=payload.end_date,
            target_id=payload.target_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/studio/history", response_model=List[Dict[str, Any]])
def list_studio_report_history(current_user: Dict[str, Any] = Depends(get_current_user)) -> List[Dict[str, Any]]:
    return report_studio_service.list_history(current_user["id"])


@router.get("/studio/download/{report_id}")
def download_studio_report(report_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> Response:
    try:
        pdf_bytes, filename = report_studio_service.download_recorded_report(current_user, report_id)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/", response_model=List[EvaluationReportOut])
def list_reports(current_user: Dict[str, Any] = Depends(get_current_user)) -> List[Dict[str, Any]]:
    cursor = get_collection("evaluation_reports").find({"user_id": current_user["id"]}).sort("created_at", -1)
    return serialize_docs(cursor)


@router.get("/{interview_id}", response_model=EvaluationReportOut)
def get_report(interview_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    report = get_collection("evaluation_reports").find_one(
        {"interview_id": interview_id, "user_id": current_user["id"]}
    )
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation report not found.")
    serialized = serialize_doc(report)
    assert serialized is not None
    return serialized


@router.get("/{interview_id}/pdf")
def download_report_pdf(interview_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> Response:
    s_oid = validate_object_id(interview_id, "interview_id")
    session = get_collection("interviews").find_one({"_id": s_oid, "user_id": current_user["id"]})
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found.")

    report = get_collection("evaluation_reports").find_one(
        {"interview_id": interview_id, "user_id": current_user["id"]}
    )
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation report not generated yet. Complete or end the interview first.",
        )

    questions = serialize_docs(
        get_collection("interview_questions").find({"interview_id": interview_id}).sort("question_number", 1)
    )
    answers = serialize_docs(
        get_collection("interview_answers").find({"interview_id": interview_id}).sort("question_number", 1)
    )
    ans_map = {a["question_id"]: a for a in answers}
    qa_pairs = [
        {
            "question_text": q["question_text"],
            "answer_text": ans_map[q["id"]]["answer_text"] if q["id"] in ans_map else "(No answer)",
            "score": ans_map[q["id"]].get("score", "N/A") if q["id"] in ans_map else "N/A",
        }
        for q in questions
    ]

    pdf_bytes = generate_interview_pdf(
        candidate_name=current_user.get("full_name", "Candidate"),
        session=serialize_doc(session) or {},
        report=serialize_doc(report) or {},
        qa_pairs=qa_pairs,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="interview_report_{interview_id}.pdf"'},
    )
