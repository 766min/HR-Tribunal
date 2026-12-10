from src.backend.domain.models import Review


class FixedModel:
    """가상 시연과 테스트에서 키워드로 점수를 매긴다. 실제 지원서에는 쓰지 않는다."""

    async def review(self, reviewer, criteria, evidence, rubric, peer):
        results = []
        for criterion in criteria:
            quote = next((fact.key for fact in evidence if criterion.lower() in fact.quote.lower()), "")
            score = 2 if quote else 0
            if rubric == "v2" and quote and criterion == "outcomes":
                score = 3
            results.append(Review(criterion, score, quote))
        return results