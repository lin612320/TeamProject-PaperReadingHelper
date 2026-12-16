#!/usr/bin/env python3
"""Offline, page-limited chunk comparison. Output is diagnostic, not ingestion.

Example: .venv/Scripts/python.exe scripts/chunk_comparison_experiment.py
Each run creates a new directory under snapshots; no existing files are replaced.
"""
import os
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TRANSFORMERS_OFFLINE'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
import sys
import re
import json
import time
import statistics
import hashlib
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.services import chunker, pdf_extractor

# Literal excerpts selected from PDF text independently of any chunking output.
SAMPLES = [
 ('attention', 'data/attention.pdf', 1, 'We propose a new simple network architecture, the Transformer, based solely on attention mechanisms, dispensing with recurrence and convolutions entirely.'),
 ('adaptive', 'data/baseline/adaptive-rag/adaptive-rag.pdf', 1, 'In this work, we propose a novel adaptive QA framework that can dynamically select the most suitable strat- egy for (retrieval-augmented) LLMs from the simplest to the most sophisticated ones based on the query complexity.'),
 ('rtdetr', 'data/baseline/rt-detr/rt-detr.pdf', 1, 'In addition, RT-DETR supports flexible speed tuning by adjusting the number of decoder layers to adapt to various scenarios without retraining.'),
 ('hillside', 'data/A novel multimodal fusion deep network for identifying hillside urban expansion.pdf', 2, 'Accurate HUE identification is therefore essential for understanding land-use conflicts and optimizing urban spatial planning in hilly regions.'),
]
TARGET = 700
OVERLAP = 100
MAX_PAGES = 7
# Literal source excerpts, checked separately on their physical PDF pages.
EXTRA_CHECKS = {
    'hillside': [
        ('HUE abstract expansion', 2, 'Hillside urban expansion (HUE) threatens fragile and sensitive mountainous and hilly ecosystems,'),
        ('MFSCA description', 6, 'In the design of the encoder structure, we propose MFSCA module (Figure 3).'),
        ('MFSCA equation introduction', 6, 'Mathematically, MFSCA can be formulated as follows:'),
        ('MFSCA equation explanation', 6, 'where F represents the input feature, Att and Out respectively represent the attention map and output,'),
        ('long paragraph', 6, 'Then, training and validation datasets were generated.'),
        ('cross page ending', 6, 'FCA basic block employed a 7 × 7 scaling ratio to ensure information alignment across different stages. The'),
        ('cross page continuation', 7, 'scaling ratio was further adjusted based on the channel size of the specific task to optimise feature representation.'),
    ]
}
# Manually selected source-page heading checkpoints; not inferred from scheme output.
HEADING_CHECKS = {'attention': (2, '1 Introduction'), 'adaptive': (1, '1 Introduction'),
                  'rtdetr': (1, '1. Introduction'), 'hillside': (2, '1. Introduction')}
HEADING = re.compile(r'^(?:\d{1,2}(?:\.\d{1,2}){0,3}\.?\s+[A-Z][^.!?]{1,75}|Abstract|Introduction|Conclusion|Conclusions|References|Acknowledg(?:e)?ments)$', re.I)
SENTENCE_END = re.compile(r'(?<=[.!?。！？])(?:[\"\'”’)]*)\s+')


def normalize(s):
    return re.sub(r'\s+', ' ', s).strip()


def page_paragraphs(blocks, with_paragraph_numbers=False):
    """Return legacy pairs, or triples with original one-based paragraph numbers."""
    layout = chunker.build_page_layout(blocks)
    ordered = chunker._order_page_blocks(blocks, layout)
    return [(p, b.get('order', order) + 1, index) if with_paragraph_numbers
            else (p, b.get('order', order) + 1)
            for b, order in ordered
            for index, (_, p, status) in enumerate(chunker._split_block_paragraphs(b['text']), 1)
            if status == 'keep']


def is_heading(text):
    return bool(HEADING.fullmatch(normalize(text)))


def make_units(paragraphs, improved_sentences=False):
    units = []
    for paragraph in paragraphs:
        text, block = paragraph[:2]
        parts = []
        first, sep, rest = text.partition('\n')
        if sep and is_heading(first) and rest.strip():
            parts.append((first + sep, True))
            text = rest
        if is_heading(text):
            parts.append((text, True))
        else:
            start = 0
            pattern = re.compile(r'(?<=[.!?。！？])[\"\'”’)]*\s+|(?<=[。！？])(?=\S)') if improved_sentences else SENTENCE_END
            for match in pattern.finditer(text):
                if improved_sentences and re.search(r'\bet\s+al\.\s*$', text[start:match.end()], re.I):
                    continue
                parts.append((text[start:match.end()], False))
                start = match.end()
            if start < len(text):
                parts.append((text[start:], False))
        offset = 0
        for t, h in parts:
            if t:
                unit = {'text': t, 'block': block, 'heading': h}
                if len(paragraph) == 3:
                    unit.update(paragraph=paragraph[2], paragraph_start=offset,
                                paragraph_end=offset + len(t))
                units.append(unit)
                offset += len(t)
    return units


def partition(units, mode, vectors=None, diagnostic=None, overlap_strategy='sentences'):
    """Pack sentences; optionally append per-chunk content-to-paragraph spans.

    Tracing requires units from make_units() with paragraph-number triples.
    Offsets are zero-based, end-exclusive in stripped source paragraphs and
    chunk content; inserted separators and overlap are explicitly marked.
    """
    if overlap_strategy not in ('sentences', 'word_tail'):
        raise ValueError('unknown overlap strategy')
    if diagnostic is not None and any(
            not all(key in unit for key in ('paragraph', 'paragraph_start', 'paragraph_end'))
            for unit in units):
        raise ValueError('diagnostic requires paragraph-numbered units')
    expanded = []
    for index, unit in enumerate(units):
        t = unit['text']
        offset = unit.get('paragraph_start', 0)
        while len(t) > TARGET:
            n = t.rfind(' ', 0, TARGET + 1)
            n = n + 1 if n > TARGET // 2 else TARGET
            piece = {**unit, 'text': t[:n], 'vector_index': index,
                     'word_cut_after': bool(t[n-1:n].isalnum() and t[n:n+1].isalnum())}
            if 'paragraph_start' in unit:
                piece.update(paragraph_start=offset, paragraph_end=offset + n)
            expanded.append(piece)
            offset += n
            t = t[n:]
        if t:
            piece = {**unit, 'text': t, 'vector_index': index}
            if 'paragraph_start' in unit:
                piece.update(paragraph_start=offset, paragraph_end=offset + len(t))
            expanded.append(piece)
    if not expanded:
        return []
    # Between source paragraphs, preserve the production separator.
    # The unit block alone is insufficient to identify paragraph, so source units
    # are joined with a single newline. Both content and mapping remain explicit.
    groups, start = [], 0
    while start < len(expanded):
        total = 0
        end = start
        options = []
        while end < len(expanded):
            u = expanded[end]
            add = len(u['text']) + (1 if end > start else 0)
            if end > start and total + add > TARGET:
                break
            if mode == 'B' and end > start and u['heading']:
                break
            total += add
            end += 1
            if end < len(expanded) and total >= TARGET * .55:
                options.append(end)
        if mode == 'C' and vectors is not None and len(options) > 1:
            import numpy as np
            def distance(i):
                a, b = expanded[i-1]['vector_index'], expanded[i]['vector_index']
                return float(1 - np.dot(vectors[a], vectors[b])) if a != b else -1.0
            end = max(options, key=distance)
        groups.append(expanded[start:end])
        start = end
    chunks = []
    previous = ''
    previous_units = []
    for group in groups:
        body = '\n'.join(u['text'] for u in group)
        # Whole-sentence overlap only; do not split words for overlap.
        prefix = previous
        content = prefix + ('\n\n' if prefix else '') + body
        chunks.append({'content': content, 'core': body, 'overlap': len(prefix),
                       'word_cut_after': group[-1].get('word_cut_after', False),
                       'blocks': sorted(set(u['block'] for u in group)),
                       'headings': [u['text'].strip() for u in group if u['heading']]})
        if diagnostic is not None:
            spans = []
            pos = 0
            for overlap, items in ((True, previous_units), (False, group)):
                if overlap is False and previous_units:
                    spans.append({'kind': 'separator', 'start': pos, 'end': pos + 2, 'overlap': False})
                    pos += 2
                for i, u in enumerate(items):
                    if i:
                        spans.append({'kind': 'separator', 'start': pos, 'end': pos + 1, 'overlap': overlap})
                        pos += 1
                    end = pos + len(u['text'])
                    spans.append({'kind': 'source', 'start': pos, 'end': end, 'overlap': overlap,
                                  'block': u['block'], 'paragraph': u['paragraph'],
                                  'paragraph_start': u['paragraph_start'], 'paragraph_end': u['paragraph_end']})
                    pos = end
            diagnostic.append({'overlap_length': len(prefix), 'spans': spans})
        previous = ''
        previous_units = []
        if overlap_strategy == 'word_tail':
            # Select a consecutive suffix of the previous core, without cutting a word.
            # If no word starts within the budget, leave overlap empty.
            start = next((m.start() for m in re.finditer(r'\S+', body)
                          if m.start() >= len(body) - OVERLAP), len(body))
            pos = 0
            for u in group:
                end = pos + len(u['text'])
                if end > start:
                    cut = max(0, start - pos)
                    piece = {**u, 'text': u['text'][cut:]}
                    if 'paragraph_start' in piece:
                        piece['paragraph_start'] += cut
                    previous_units.append(piece)
                pos = end + 1
            previous = '\n'.join(u['text'] for u in previous_units)
        else:
            for u in reversed(group):
                candidate = u['text'] + ('\n' + previous if previous else '')
                if len(candidate) > OVERLAP:
                    break
                previous = candidate
                previous_units.insert(0, u)
    return chunks


def stats(chunks):
    lengths = sorted(len(c['content']) for c in chunks)
    cores = [c['core'] for c in chunks]
    # Proxies: no claim about linguistic correctness; avoid counting page boundaries.
    interior = cores[:-1]
    return {'chunks': len(chunks), 'length_min': min(lengths, default=0),
            'length_median': statistics.median(lengths) if lengths else 0,
            'length_max': max(lengths, default=0),
            'length_mean': round(statistics.mean(lengths), 1) if lengths else 0,
            'overlap_chars': sum(c['overlap'] for c in chunks),
            'overlap_nonzero': sum(c['overlap'] > 0 for c in chunks),
            'end_not_sentence_punctuation_proxy': sum(not re.search(r'[.!?。！？][\"\'”’)]*\s*$', x) for x in interior),
            'end_alphanumeric_proxy': sum(bool(re.search(r'[A-Za-z0-9]$', x.rstrip())) for x in interior)}


def main():
    out = ROOT / 'snapshots' / ('chunk_comparison_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    out.mkdir(parents=True, exist_ok=False)
    report = {'parameters': {'target_core_chars': TARGET, 'max_pages': MAX_PAGES,
              'baseline_overlap_chars': OVERLAP, 'alternative_overlap': 'whole sentences <=100 chars',
              'C_break': 'max adjacent cosine distance among allowed sentence boundaries at 55%-100% of target',
              'heading_rule': HEADING.pattern, 'sentence_rule': SENTENCE_END.pattern}, 'documents': []}
    model = None
    start = time.perf_counter()
    try:
        import torch
        from sentence_transformers import SentenceTransformer
        device = 'cuda' if torch.cuda.is_available() else 'cpu'
        model = SentenceTransformer('BAAI/bge-m3', device=device, local_files_only=True)
        report['model'] = {'status': 'loaded', 'device': device, 'load_seconds': round(time.perf_counter()-start, 3)}
    except Exception as e:
        report['model'] = {'status': 'unavailable', 'error': f'{type(e).__name__}: {e}', 'load_seconds': round(time.perf_counter()-start, 3)}
    for label, rel, check_page, quote in SAMPLES:
        path = ROOT / rel
        t = time.perf_counter()
        blocks, total_pages = pdf_extractor.extract_blocks(str(path))
        blocks = [b for b in blocks if b['page'] <= MAX_PAGES]
        doc = {'name': label, 'file': rel, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
               'pdf_pages': total_pages, 'pages_examined': min(total_pages, MAX_PAGES),
               'extraction_seconds': round(time.perf_counter()-t, 3), 'schemes': {}}
        # PDF source verification is independent of chunk generation.
        import pymupdf
        with pymupdf.open(path) as pdf:
            source_text = pdf[check_page - 1].get_text('text', sort=False)
            heading_page, heading_quote = HEADING_CHECKS[label]
            heading_source = pdf[heading_page - 1].get_text('text', sort=False)
        check = {'page': check_page, 'quote': quote, 'present_in_pdf_extraction': normalize(quote) in normalize(source_text)}
        extra = []
        with pymupdf.open(path) as pdf:
            if label == 'hillside':
                formula_page = pdf[5].get_text('text', sort=False)
                start_marker = 'Mathematically, MFSCA can be'
                end_marker = 'where F represents the input feature'
                if start_marker in formula_page and end_marker in formula_page:
                    doc['formula_extraction'] = {
                        'physical_page': 6,
                        'raw_text': formula_page[formula_page.index(start_marker):formula_page.index(end_marker)],
                        'usable_as_equation': False,
                        'note': 'Extractor linearizes mathematical layout; inspect original PDF, do not reconstruct formula from this text.'}
            for name, page_no, excerpt in EXTRA_CHECKS.get(label, []):
                page_text = pdf[page_no - 1].get_text('text', sort=False)
                extra.append({'name': name, 'page': page_no, 'quote': excerpt,
                              'present_in_pdf_extraction': normalize(excerpt) in normalize(page_text)})
        # A complete extracted paragraph, selected by a fixed opening, is a distinct
        # long-paragraph checkpoint rather than a synthetic text fixture.
        if label == 'hillside':
            candidates = [p for p, _ in page_paragraphs([b for b in blocks if b['page'] == 6])
                          if p.startswith('Then, training and validation datasets were generated.')]
            if candidates:
                extra.append({'name': 'complete long extracted paragraph', 'page': 6,
                              'quote': candidates[0], 'present_in_pdf_extraction': True})
        doc['extra_checkpoints'] = extra
        doc['heading_checkpoint'] = {'page': heading_page, 'quote': heading_quote,
             'present_in_pdf_extraction': normalize(heading_quote) in normalize(heading_source)}
        all_results = {key: [] for key in ('baseline', 'A', 'B', 'C')}
        all_traces = {key: [] for key in all_results}
        timings = {key: 0.0 for key in all_results}
        t = time.perf_counter()
        trace = []
        baseline = chunker.build_chunks(blocks, diagnostic=trace)
        all_traces['baseline'] = trace
        timings['baseline'] = time.perf_counter()-t
        source_paragraphs = {(b['page'], b.get('order', 0) + 1, i): para
                             for b in blocks
                             for i, (_, para, status) in enumerate(chunker._split_block_paragraphs(b['text']), 1)
                             if status == 'keep'}
        for c, tr in zip(baseline, trace):
            n = tr['overlap_length']
            sources = [s for s in tr['spans'] if s['kind'] == 'source' and not s['overlap']]
            cut = False
            if sources:
                last = sources[-1]
                p = source_paragraphs[(c['page'], last['block'], last['paragraph'])]
                k = last['paragraph_end']
                cut = bool(k < len(p) and p[k-1:k].isalnum() and p[k:k+1].isalnum())
            all_results['baseline'].append({'page': c['page'], 'content': c['content'],
                'word_cut_after': cut,
                'core': c['content'][n+2:] if n else c['content'], 'overlap': n,
                'blocks': sorted({s['block'] for s in tr['spans'] if s['kind'] == 'source'}), 'headings': []})
        heading_candidates = []
        embedding_seconds = 0.0
        for page in range(1, min(total_pages, MAX_PAGES)+1):
            paragraphs = page_paragraphs([b for b in blocks if b['page'] == page], with_paragraph_numbers=True)
            units = make_units(paragraphs)
            heading_candidates.extend({'page': page, 'block': u['block'], 'text': u['text'].strip()} for u in units if u['heading'])
            vectors = None
            if model and units:
                t = time.perf_counter()
                vectors = model.encode([u['text'] for u in units], batch_size=16, normalize_embeddings=True, show_progress_bar=False, convert_to_numpy=True)
                if report['model']['device'] == 'cuda':
                    torch.cuda.synchronize()
                embedding_seconds += time.perf_counter()-t
            for scheme in ('A', 'B', 'C'):
                if scheme == 'C' and model is None:
                    continue
                t = time.perf_counter()
                result = partition(units, scheme, vectors, diagnostic=all_traces[scheme])
                timings[scheme] += time.perf_counter()-t
                for c in result:
                    c['page'] = page
                all_results[scheme].extend(result)
        doc['heading_candidates'] = heading_candidates
        doc['heading_checkpoint']['recognized'] = any(h['page'] == heading_page and normalize(h['text']) == normalize(heading_quote) for h in heading_candidates)
        doc['embedding_seconds'] = round(embedding_seconds, 3) if model else None
        for scheme, chunks in all_results.items():
            if scheme == 'C' and model is None:
                doc['schemes'][scheme] = {'status': 'unavailable'}
                continue
            # Evaluate interior boundaries within each page only.
            summary = stats(chunks)
            summary.update({'partition_seconds': round(timings[scheme], 4),
                            'core_end_inside_alphanumeric_run': sum(c.get('word_cut_after', False) for c in chunks),
                            'checkpoint_found_in_one_chunk': any(c['page'] == check_page and normalize(quote) in normalize(c['content']) for c in chunks)})
            summary['end_not_sentence_punctuation_proxy'] = 0
            summary['end_alphanumeric_proxy'] = 0
            for page in range(1, min(total_pages, MAX_PAGES)+1):
                s = stats([c for c in chunks if c['page'] == page])
                summary['end_not_sentence_punctuation_proxy'] += s['end_not_sentence_punctuation_proxy']
                summary['end_alphanumeric_proxy'] += s['end_alphanumeric_proxy']
            summary['extra_checkpoint_found_in_one_chunk'] = {
                item['name']: any(c['page'] == item['page'] and normalize(item['quote']) in normalize(c['content']) for c in chunks)
                for item in extra}
            doc['schemes'][scheme] = summary
            from visualize_chunks import comparison_pdf
            summary['word_mapping'] = comparison_pdf(path, out / f'{label}_{scheme}.pdf', blocks, chunks, MAX_PAGES, traces=all_traces[scheme])
            with (out / f'{label}_{scheme}.txt').open('x', encoding='utf-8') as f:
                f.write(f'{rel} | {scheme} | source blocks are extractor 1-based; overlap is prefixed text\n')
                for i,c in enumerate(chunks):
                    f.write(f"\n{'='*24} chunk {i} page {c['page']} blocks {c['blocks']} overlap {c['overlap']} length {len(c['content'])} headings {c['headings']} {'='*24}\n{c['content']}\n")
        doc['checkpoint'] = check
        report['documents'].append(doc)
    (out / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = ['OFFLINE CHUNK EXPERIMENT', 'PDF physical pages 1-7 only; no OCR, DB or index. See results.json for hashes, rules and exact checkpoint quotes.',
             'PDF diagrams show strictly aligned word boxes; partial words use whole-word boxes. Solid = core, dashed = overlap for every scheme; dotted = coarse block fallback, * = failed mapping (possibly unlocated). Inserted separators have no source coordinates. See word_mapping counts in results.json.',
             'Core target 700 characters. Baseline overlap = previous core tail up to 100 characters; A/B/C overlap = whole trailing sentences up to 100 characters.',
             'A = sentence packing; B = A plus heading barriers; C = max adjacent BGE-M3 sentence cosine distance at 55%-100% of target.',
             'Alternatives insert newlines between source units; PDF extraction, reading order and sentence/heading rules are fallible.',
             'Boundary proxies count core endings without punctuation / ending in ASCII alphanumeric on non-final chunks per page; neither proves a broken sentence or word.',
             'core_end_inside_alphanumeric_run checks actual adjacent source characters at core boundaries, not overlap starts, linguistic words or extraction damage.',
             'Pages are isolated, so cross-page evidence cannot fit one chunk. Equations, tables, columns and hyphenation can be damaged by extraction.',
             'Fixed excerpts and headings are small diagnostic checks, not a representative labeled benchmark. Inspect the PDF and full chunk files manually.',
             'Timing: partition excludes extraction and embedding; CPU/GPU model load and embedding are separately recorded; single runs, not a benchmark.',
             f"Model: {report['model']}", '']
    for d in report['documents']:
        lines += [f"{d['name']} | {d['file']} | pages {d['pages_examined']}/{d['pdf_pages']} | extract {d['extraction_seconds']}s | embed {d['embedding_seconds']}s",
                  f"  source excerpt: {d['checkpoint']}", f"  source heading: {d['heading_checkpoint']}"]
        for name, row in d['schemes'].items():
            lines.append(f'  {name}: {row}')
        lines.append(f"  heading candidates: {d['heading_candidates']}")
        lines.append('')
    (out / 'comparison.txt').write_text('\n'.join(lines), encoding='utf-8')
    print('OUTPUT', out)
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
