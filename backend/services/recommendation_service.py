from collections import Counter
from typing import Dict, List
from backend.database.connection import get_collection


class RecommendationService:
    """Computes personalized learning recommendations from historical evaluations and resumes."""

    def get_recommended_topics(self, user_id: str, limit: int = 8) -> List[str]:
        topic_counts: Counter[str] = Counter()

        reports = get_collection("evaluation_reports").find({"user_id": user_id}).sort("created_at", -1).limit(10)
        for rep in reports:
            for topic in rep.get("recommended_topics", []):
                if topic:
                    topic_counts[topic] += 2

        latest_resume = get_collection("resumes").find_one({"user_id": user_id}, sort=[("uploaded_at", -1)])
        if latest_resume:
            analysis = latest_resume.get("analysis", {})
            for concept in analysis.get("missing_technical_concepts", []):
                if concept:
                    topic_counts[concept] += 1
            for weak in analysis.get("weak_areas", []):
                if weak:
                    topic_counts[weak] += 1

        if not topic_counts:
            return [
                "Data Structures & Algorithms",
                "REST API Design & Security",
                "Database Indexing & Query Optimization",
                "Behavioral STAR Method Storytelling",
            ][:limit]

        return [topic for topic, _ in topic_counts.most_common(limit)]


recommendation_service = RecommendationService()
