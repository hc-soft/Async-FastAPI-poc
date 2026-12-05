"""
matching_generator.processor
----------------------------

Matching engine: DUMMY IMPLEMENTATION.

The real scoring algorithm is not part of this public repository. This placeholder
keeps the exact same public interface (MatchingProcessor, compute_all_matches,
compute_matches_for_person, MatchItem) so that the API, the async jobs and the tests
work end to end.

Dummy rule: the score is the percentage of questions answered identically by both
persons (0 to 100). It carries no business meaning.
"""

from typing import Any, Dict, List

from .models import MatchItem


class MatchingProcessor(object):
    def __init__(self, questionnaire_data: Dict[str, Any]):
        """ @param questionnaire_data: dict with 'content_json' and/or 'processed_questions_json'
            (unused by the dummy implementation, kept for interface compatibility) """
        self.questionnaire = (questionnaire_data or {}).get('content_json') or {}

    @staticmethod
    def _normalize(responses: Any) -> Dict[str, str]:
        """ Accept {question_code: answer} or [{question_code, value_code}, ...] """
        if isinstance(responses, dict):
            return {str(k): str(v) for k, v in responses.items()}
        if isinstance(responses, list):
            return {
                str(r.get('question_code')): str(r.get('value_code'))
                for r in responses
                if isinstance(r, dict)
            }
        return {}

    def compute_final_match_score(self, profile_a: Any, profile_b: Any) -> Dict[str, Any]:
        """ Dummy score: share of identical answers on the common questions.
            @return: {"score": 0-100, "explanations": [...], "breakdown": {...}}
        """
        a = self._normalize(profile_a)
        b = self._normalize(profile_b)
        common = sorted(set(a) & set(b))
        if not common:
            return {"score": 0.0, "explanations": ["No common question"], "breakdown": {}}

        same = sum(1 for q in common if a[q] == b[q])
        score = round(100.0 * same / len(common), 1)
        return {
            "score": score,
            "explanations": [f"{same} identical answer(s) out of {len(common)} (dummy rule)"],
            "breakdown": {"identical_answers": float(same), "compared_questions": float(len(common))},
        }

    def compute_all_matches(self, persons: List[Dict[str, Any]], others: List[Dict[str, Any]],
                            limit: int = 10) -> List[Dict[str, List[MatchItem]]]:
        """ Compute the best matches of each person against all others
            @param persons: [{"id": ..., "responses_json": ...}]
            @param others: candidates, same format
            @param limit: number of matches kept per person
        """
        return [
            {"id": p["id"], "matches": self.compute_matches_for_person(p["id"], p["responses_json"], others, limit)}
            for p in persons or []
        ]

    def compute_matches_for_person(self, person_id: str, person_responses: Any,
                                   others: List[Dict[str, Any]], limit: int = 10) -> List[MatchItem]:
        """ Compute the best matches of a single person (the person itself is excluded) """
        matches = []
        for other in others or []:
            oid = other.get('id')
            if oid == person_id:
                continue
            result = self.compute_final_match_score(person_responses, other.get('responses_json'))
            matches.append(MatchItem(id=oid, score=result["score"],
                                     explanations=result["explanations"], breakdown=result["breakdown"]))
        matches.sort(key=lambda m: m.score, reverse=True)
        return matches[:limit]
