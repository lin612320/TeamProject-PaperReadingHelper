import importlib.util
from pathlib import Path

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location('chunk_experiment', Path(__file__).resolve().parents[1] / 'scripts' / 'chunk_comparison_experiment.py')
experiment = importlib.util.module_from_spec(spec)
spec.loader.exec_module(experiment)


def test_heading_from_first_line_and_not_sentence():
    units = experiment.make_units([('1. Introduction\nThis is an ordinary sentence. Another sentence.', 2)])
    assert units[0]['heading']
    assert units[0]['text'] == '1. Introduction\n'
    assert not experiment.is_heading('This is an ordinary sentence.')
    assert ''.join(u['text'] for u in units) == '1. Introduction\nThis is an ordinary sentence. Another sentence.'


def test_structural_boundary_uses_heading():
    units = experiment.make_units([('First sentence.', 1), ('2 Methods\nHere is the method.', 2)])
    a = experiment.partition(units, 'A')
    b = experiment.partition(units, 'B')
    assert len(a) == 1
    assert len(b) == 2
    assert b[1]['headings'] == ['2 Methods']


def test_semantic_prefers_largest_distance_and_keeps_all_sentences():
    units = [{'text': str(i) * 200 + '.', 'block': i, 'heading': False} for i in range(4)]
    vectors = np.array([[1., 0.], [1., 0.], [0., 1.], [0., 1.]])
    out = experiment.partition(units, 'C', vectors)
    assert len(out) == 2
    assert out[0]['blocks'] == [0, 1]
    assert out[1]['blocks'] == [2, 3]


def test_oversize_and_overlap_keep_core_characters():
    units = [{'text': 'word ' * 300, 'block': 1, 'heading': False}]
    result = experiment.partition(units, 'A')
    assert ''.join(c['core'].replace('\n', '') for c in result) == units[0]['text']
    assert all(len(c['core']) <= experiment.TARGET for c in result)


def test_unbreakable_run_is_marked_as_word_cut():
    units = [{'text': 'a' * 900, 'block': 1, 'heading': False}]
    chunks = experiment.partition(units, 'A')
    assert chunks[0]['word_cut_after'] is True
    assert chunks[1]['word_cut_after'] is False


def test_proxy_and_normalization():
    assert experiment.normalize('one\n two') == 'one two'
    s = experiment.stats([{'content': 'word', 'core': 'word', 'overlap': 0}, {'content': 'End.', 'core': 'End.', 'overlap': 0}])
    assert s['end_alphanumeric_proxy'] == 1


def test_fixed_checks_cover_formula_and_cross_page():
    checks = {name: page for name, page, _ in experiment.EXTRA_CHECKS['hillside']}
    assert checks['HUE abstract expansion'] == 2
    assert checks['MFSCA equation introduction'] == 6
    assert checks['MFSCA equation explanation'] == 6
    assert checks['cross page ending'] == 6
    assert checks['cross page continuation'] == 7
    assert experiment.MAX_PAGES >= 7


def test_paragraph_numbers_include_filtered_entries():
    blocks = [{'text': 'first paragraph\n\n12\n\nthird paragraph', 'order': 0}]
    assert experiment.page_paragraphs(blocks) == [('first paragraph', 1), ('third paragraph', 1)]
    assert experiment.page_paragraphs(blocks, True) == [
        ('first paragraph', 1, 1), ('third paragraph', 1, 3)]


@pytest.mark.parametrize('mode', ['A', 'B', 'C'])
def test_diagnostic_tracks_source_and_overlap_without_changing_output(mode):
    paragraphs = [
        ('1. Introduction\nFirst sentence. Second sentence.', 1, 1),
        ('word ' * 145 + 'End. Next.', 1, 3),
        ('2 Methods\nFinal sentence.', 2, 1),
    ]
    units = experiment.make_units(paragraphs)
    legacy = experiment.make_units([(text, block) for text, block, _ in paragraphs])
    vectors = np.tile([1., 0.], (len(units), 1))
    trace = []
    chunks = experiment.partition(units, mode, vectors, diagnostic=trace)
    assert chunks == experiment.partition(legacy, mode, vectors)
    sources = {(block, number): text for text, block, number in paragraphs}
    assert len(chunks) == len(trace)
    assert any(span['overlap'] for record in trace for span in record['spans'])
    core_ranges = {key: [] for key in sources}
    for chunk, record in zip(chunks, trace):
        assert record['overlap_length'] == chunk['overlap']
        position = 0
        for span in record['spans']:
            assert span['start'] == position
            position = span['end']
            text = chunk['content'][span['start']:span['end']]
            if span['kind'] == 'source':
                key = (span['block'], span['paragraph'])
                assert text == sources[key][span['paragraph_start']:span['paragraph_end']]
                if not span['overlap']:
                    core_ranges[key].append((span['paragraph_start'], span['paragraph_end']))
            else:
                assert text in ('\n', '\n\n')
        assert position == len(chunk['content'])
    for key, ranges in core_ranges.items():
        assert ranges[0][0] == 0
        assert all(a[1] == b[0] for a, b in zip(ranges, ranges[1:]))
        assert ranges[-1][1] == len(sources[key])


def test_unbreakable_traced_split_has_contiguous_source_offsets():
    units = experiment.make_units([('x' * 900, 4, 2)])
    trace = []
    chunks = experiment.partition(units, 'A', diagnostic=trace)
    assert chunks[0]['word_cut_after']
    spans = [record['spans'][0] for record in trace]
    assert [(s['paragraph_start'], s['paragraph_end']) for s in spans] == [(0, 700), (700, 900)]


def test_diagnostic_rejects_units_without_paragraph_identity():
    with pytest.raises(ValueError, match='paragraph-numbered'):
        experiment.partition(experiment.make_units([('Sentence.', 1)]), 'A', diagnostic=[])


def test_improved_sentences_preserve_academic_abbreviation_and_chinese():
    text = 'Yang et al. 2022 studied this. Next sentence.第一句。第二句！'
    units = experiment.make_units([(text, 1, 1)], improved_sentences=True)
    assert ''.join(u['text'] for u in units) == text
    assert units[0]['text'] == 'Yang et al. 2022 studied this. '
    assert units[-2]['text'].endswith('第一句。')
    assert units[-1]['text'] == '第二句！'


def test_word_tail_reuses_exact_core_suffix_and_traces():
    paragraphs = [(' '.join(['academic'] * 120) + '. Next sentence.', 1, 1)]
    units = experiment.make_units(paragraphs, improved_sentences=True)
    trace = []
    original = experiment.partition(units, 'A')
    chunks = experiment.partition(units, 'A', diagnostic=trace, overlap_strategy='word_tail')
    assert [c['core'] for c in chunks] == [c['core'] for c in original]
    for index, (chunk, record) in enumerate(zip(chunks, trace)):
        assert record['overlap_length'] == chunk['overlap'] <= experiment.OVERLAP
        if index and chunk['overlap']:
            prefix = chunk['content'][:chunk['overlap']]
            assert chunks[index - 1]['core'].endswith(prefix)
            assert not (len(prefix) < len(chunks[index - 1]['core']) and
                        chunks[index - 1]['core'][-len(prefix)-1].isalnum() and prefix[0].isalnum())
        pos = 0
        for span in record['spans']:
            assert span['start'] == pos
            text = chunk['content'][span['start']:span['end']]
            if span['kind'] == 'source':
                assert text == paragraphs[0][0][span['paragraph_start']:span['paragraph_end']]
            pos = span['end']
        assert pos == len(chunk['content'])


def test_word_tail_does_not_invent_boundary_inside_long_word():
    units = experiment.make_units([('x' * 900, 1, 1)])
    chunks = experiment.partition(units, 'A', overlap_strategy='word_tail')
    assert chunks[1]['overlap'] == 0


def test_word_tail_multi_source_trace_reconstructs_content():
    paragraphs = [('One. ' * 80, 1, 1), ('Two. ' * 80, 2, 1), ('Three. ' * 80, 3, 1)]
    units = experiment.make_units(paragraphs)
    trace = []
    chunks = experiment.partition(units, 'A', diagnostic=trace, overlap_strategy='word_tail')
    sources = {(block, number): text for text, block, number in paragraphs}
    for index, (chunk, record) in enumerate(zip(chunks, trace)):
        if index and chunk['overlap']:
            assert chunks[index - 1]['core'].endswith(chunk['content'][:chunk['overlap']])
        pos = 0
        for span in record['spans']:
            assert span['start'] == pos
            piece = chunk['content'][span['start']:span['end']]
            if span['kind'] == 'source':
                assert piece == sources[span['block'], span['paragraph']][span['paragraph_start']:span['paragraph_end']]
            pos = span['end']
        assert pos == len(chunk['content'])
