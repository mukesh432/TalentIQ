from collections import defaultdict
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from backend.database.connection import get_collection
from backend.database.models import serialize_docs
from backend.services.recommendation_service import recommendation_service
from backend.services.unified_analytics_service import unified_analytics_service
from backend.utils.security import get_current_user
from shared.schemas.analytics import (
    DashboardAnalytics,
    InterviewComparisonItem,
    SkillMetric,
    WeeklyProgressPoint,
)

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/dashboard", response_model=DashboardAnalytics)
def get_dashboard_analytics(current_user: Dict[str, Any] = Depends(get_current_user)) -> DashboardAnalytics:
    user_id = current_user["id"]
    total_interviews = get_collection("interviews").count_documents({"user_id": user_id})
    reports = serialize_docs(
        get_collection("evaluation_reports").find({"user_id": user_id}).sort("created_at", -1)
    )
    completed_interviews = len(reports)

    if not reports:
        return DashboardAnalytics(
            total_interviews=total_interviews,
            completed_interviews=0,
            recommended_topics=recommendation_service.get_recommended_topics(user_id),
        )

    avg_score = round(sum(r.get("overall_score", 0.0) for r in reports) / completed_interviews, 1)
    highest_score = round(max(r.get("overall_score", 0.0) for r in reports), 1)
    tech_perf = round(sum(r.get("technical_knowledge_score", 0.0) for r in reports) / completed_interviews, 1)
    hr_perf = round(sum(r.get("hr_performance_score", 0.0) for r in reports) / completed_interviews, 1)
    comm_perf = round(sum(r.get("communication_score", 0.0) for r in reports) / completed_interviews, 1)
    prob_perf = round(sum(r.get("problem_solving_score", 0.0) for r in reports) / completed_interviews, 1)

    recent_interviews = [
        InterviewComparisonItem(
            interview_id=r["interview_id"],
            date=r["created_at"],
            job_role=r.get("job_role", "Developer"),
            interview_type=r.get("interview_type", "Mixed"),
            overall_score=round(r.get("overall_score", 0.0), 1),
            technical_score=round(r.get("technical_knowledge_score", 0.0), 1),
            communication_score=round(r.get("communication_score", 0.0), 1),
        )
        for r in reports[:10]
    ]

    # Weekly progress grouping
    weekly_buckets: Dict[str, List[float]] = defaultdict(list)
    for r in reversed(reports):
        dt = r["created_at"]
        week_key = dt.strftime("%Y-W%W")
        weekly_buckets[week_key].append(float(r.get("overall_score", 0.0)))

    weekly_progress = [
        WeeklyProgressPoint(
            week_label=wk,
            average_score=round(sum(vals) / len(vals), 1),
            interviews_count=len(vals),
        )
        for wk, vals in weekly_buckets.items()
    ]

    skill_metrics = [
        SkillMetric(skill_name="Technical Knowledge", score=tech_perf, trend="up" if tech_perf >= 70 else "steady"),
        SkillMetric(skill_name="Communication", score=comm_perf, trend="up" if comm_perf >= 70 else "steady"),
        SkillMetric(skill_name="Problem Solving", score=prob_perf, trend="up" if prob_perf >= 70 else "steady"),
        SkillMetric(skill_name="HR & Behavioral", score=hr_perf, trend="up" if hr_perf >= 70 else "steady"),
    ]

    return DashboardAnalytics(
        total_interviews=total_interviews,
        completed_interviews=completed_interviews,
        average_score=avg_score,
        highest_score=highest_score,
        technical_performance=tech_perf,
        hr_performance=hr_perf,
        communication_performance=comm_perf,
        problem_solving_performance=prob_perf,
        recent_interviews=recent_interviews,
        weekly_progress=weekly_progress,
        skill_metrics=skill_metrics,
        recommended_topics=recommendation_service.get_recommended_topics(user_id),
    )


class _PlanToggleReq(BaseModel):
    completed: bool


@router.get("/unified")
def get_unified_analytics(
    days: Optional[int] = Query(default=None, ge=1, le=3650),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    return unified_analytics_service.get_unified_analytics(
        current_user["id"], days=days, start_date=start_date, end_date=end_date
    )


@router.post("/insights")
def get_ai_insights(
    days: Optional[int] = Query(default=None, ge=1, le=3650),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    unified = unified_analytics_service.get_unified_analytics(
        current_user["id"], days=days, start_date=start_date, end_date=end_date
    )
    return unified_analytics_service.generate_ai_insights(unified)


@router.get("/prep-plan")
def get_prep_plan(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    unified = unified_analytics_service.get_unified_analytics(current_user["id"])
    return {"tasks": unified_analytics_service.get_prep_plan(current_user["id"], unified)}


@router.put("/prep-plan/{task_id}")
def toggle_prep_plan_task(
    task_id: str,
    payload: _PlanToggleReq,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        tasks = unified_analytics_service.toggle_plan_task(current_user["id"], task_id, payload.completed)
        return {"tasks": tasks}
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
