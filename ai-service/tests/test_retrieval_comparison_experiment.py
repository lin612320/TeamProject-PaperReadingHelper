import importlib.util
from pathlib import Path
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('retrieval_experiment', ROOT / 'scripts' / 'retrieval_comparison_experiment.py')
exp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exp)


def test_snapshot_chunk_parser_uses_declared_lengths(tmp_path):
    path = tmp_path / 'paper_A.txt'
    path.write_text(
        '======================== chunk 0 page 1 blocks [1] overlap 0 length 5 headings [] ========================\n'
        'first\n\n'
        '======================== chunk 1 page 2 blocks [2] overlap 2 length 6 headings [] ========================\n'
        'second\n', encoding='utf-8')
    chunks = exp.load_chunks(path)
    assert [(c['chunk_index'], c['page'], c['content']) for c in chunks] == [
        (0, 1, 'first'), (1, 2, 'second')]
    assert chunks[1]['overlap_chars'] == 2


def test_missing_snapshot_reports_input_before_loading_model(tmp_path):
    with pytest.raises(FileNotFoundError, match='Snapshot results.json not found'):
        exp.main(tmp_path)


def test_snapshot_rejects_truncated_chunk(tmp_path):
    path = tmp_path / 'bad.txt'
    path.write_text(
        '======================== chunk 0 page 1 blocks [1] overlap 0 length 20 headings [] ========================\n'
        'short', encoding='utf-8')
    with pytest.raises(ValueError, match='invalid snapshot chunk length'):
        exp.load_chunks(path)


def test_cosine_ranking_is_stable_and_preserves_text():
    chunks = [{'content': 'one'}, {'content': 'two'}, {'content': 'three'}]
    matrix = np.array([[1., 0.], [0., 1.], [1., 0.]])
    results = exp.ranked(chunks, matrix, np.array([1., 0.]))
    assert [r['content'] for r in results] == ['one', 'three', 'two']
    assert [r['similarity'] for r in results] == [1., 1., 0.]


def test_all_questions_are_non_overview_and_independently_marked():
    for qid, doc, text, pages, basis in exp.QUESTIONS:
        assert not exp.RAG.is_overview_question(text), qid
        assert basis and all(1 <= p <= 7 for p in pages)


def test_privacy_preflight_blocks_known_sensitive_strings(monkeypatch):
    spec2 = importlib.util.spec_from_file_location('answer_experiment', ROOT / 'scripts' / 'retrieval_comparison_answers.py')
    answer_exp = importlib.util.module_from_spec(spec2)
    spec2.loader.exec_module(answer_exp)
    monkeypatch.setenv('USERNAME', 'ExamplePrivateUser')
    assert not answer_exp.check_private([{'content': 'ExamplePrivateUser'}], 'key-test')
    assert not answer_exp.check_private([{'content': 'Bearer abcdefghijklmnop'}], 'key-test')
    assert not answer_exp.check_private([{'content': 'key-test'}], 'key-test')
    assert answer_exp.check_private([{'content': 'paper evidence about attention'}], 'key-test')
