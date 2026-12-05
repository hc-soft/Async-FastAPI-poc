"""
tests.test_processor
--------------------

Unit tests for the dummy MatchingProcessor (interface and ordering).
"""

import pytest

from matching_generator import MatchingProcessor


@pytest.fixture
def processor():
    return MatchingProcessor({"content_json": {"questions": []}})


@pytest.fixture
def persons():
    return [
        {"id": "p1", "responses_json": {"1": 1, "2": 2, "3": 3, "4": 1}},
        {"id": "p2", "responses_json": {"1": 1, "2": 2, "3": 3, "4": 1}},  # identical to p1
        {"id": "p3", "responses_json": {"1": 1, "2": 2, "3": 1, "4": 2}},  # 2 / 4
        {"id": "p4", "responses_json": {"1": 2, "2": 1, "3": 1, "4": 2}},  # 0 / 4
    ]


def test_identical_profiles_score_100(processor):
    result = processor.compute_final_match_score({"1": 1, "2": 2}, {"1": 1, "2": 2})
    assert result["score"] == 100.0


def test_list_format_is_accepted(processor):
    a = [{"question_code": "1", "value_code": "A"}, {"question_code": "2", "value_code": "B"}]
    b = {"1": "A", "2": "C"}
    assert processor.compute_final_match_score(a, b)["score"] == 50.0


def test_no_common_question_scores_0(processor):
    assert processor.compute_final_match_score({"1": 1}, {"2": 1})["score"] == 0.0


def test_matches_are_sorted_and_exclude_self(processor, persons):
    matches = processor.compute_matches_for_person("p1", persons[0]["responses_json"], persons)
    assert [m.id for m in matches] == ["p2", "p3", "p4"]
    assert [m.score for m in matches] == [100.0, 50.0, 0.0]


def test_limit_and_batch(processor, persons):
    results = processor.compute_all_matches(persons[:2], persons, limit=1)
    assert [r["id"] for r in results] == ["p1", "p2"]
    assert all(len(r["matches"]) == 1 for r in results)
