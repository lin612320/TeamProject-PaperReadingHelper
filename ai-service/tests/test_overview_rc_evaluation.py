"""固定题库和前后比较不依赖数据库或模型。"""
import json
from unittest.mock import patch

import pytest

from scripts import overview_rc_evaluation as evaluation


def test_bank_covers_six_distinct_papers_and_negative_controls():
    cases = evaluation.make_cases([1, 2, 3, 4, 5, 6])
    assert len([c for c in cases if c["kind"] == "overview"]) >= 10
    assert len({c["paperId"] for c in cases[:6]}) == 6
    assert len([c for c in cases if c["kind"] == "negative"]) >= 1
    with pytest.raises(ValueError):
        evaluation.make_cases([1, 1, 2, 3, 4, 5])


def test_comparison_requires_same_fixed_questions_and_papers():
    cases = evaluation.make_cases([1, 2, 3, 4, 5, 6])
    before = {"label": "before", "cases": [evaluation.classify(c, "有依据", [{}]) for c in cases]}
    after = {"label": "after", "cases": [evaluation.classify(c, "本文未涉及该内容", []) for c in cases]}
    report = evaluation.compare(before, after)
    assert report["cases"][0]["before"]["citationCount"] == 1
    assert report["cases"][0]["after"]["answered"] is False
    assert report["cases"][-1]["after"]["negativePassed"] is True
    mixed_refusal = evaluation.classify(cases[0], "无法概括。本文未涉及该内容", [])
    assert mixed_refusal["answered"] is False
    after["cases"][0]["question"] = "不相同的问题"
    with pytest.raises(ValueError):
        evaluation.compare(before, after)


def test_service_errors_are_not_counted_as_refusals():
    case = evaluation.make_cases([1, 2, 3, 4, 5, 6])[0]
    with patch("scripts.overview_rc_evaluation.urllib.request.urlopen", side_effect=TimeoutError):
        result = evaluation.run_case(case, 8000)
    assert result["status"] == "error"
    assert result["answered"] is None
    assert result["citationCount"] is None


def test_output_cannot_overwrite_existing_file(tmp_path):
    path = tmp_path / "result.json"
    evaluation.write_new(path, {"result": 1})
    with pytest.raises(FileExistsError):
        evaluation.write_new(path, {"result": 2})
    assert json.loads(path.read_text(encoding="utf-8")) == {"result": 1}
