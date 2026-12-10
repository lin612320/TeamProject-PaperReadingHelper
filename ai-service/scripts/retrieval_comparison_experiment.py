#!/usr/bin/env python3
"""Controlled retrieval experiment using immutable chunk-comparison snapshots, never a DB.

Run from ai-service with its venv: python scripts/retrieval_comparison_experiment.py SNAPSHOT_DIR
Uses local BGE-M3 only. External calls are disabled pending privacy review.
Results are checkpointed locally; no DB connection is made.
"""
import argparse
import os
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TRANSFORMERS_OFFLINE'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
import sys
import json
import re
import hashlib
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import dotenv_values
from app.services import RAG, llm_client

SCHEMES = ('baseline', 'A', 'B', 'C')
# Independently picked from original PDF physical pages, not retrieval results.
QUESTIONS = [
    ('hue', 'hillside', 'HUE', [2], 'PDF abstract expands the abbreviation.'),
    ('mfsca', 'hillside', '文中 MFSCA 模块有什么作用？', [6], 'PDF describes encoder MFSCA; equation layout may not extract reliably.'),
    ('crosspage', 'hillside', 'FCA 基本模块的缩放比例如何设置和调整？', [6, 7], 'PDF sentence starts at end of page 6 and continues on page 7.'),
    ('formula', 'hillside', 'MFSCA 的数学公式是什么？', [6], 'Inspect physical PDF formula; extracted text is linearized, not a reliable equation.'),
    ('absent', 'hillside', '本文报告了在火星采集的土壤样本的化学成分吗？', [], 'Negative control; absence is limited to examined pages 1–7, not a full-paper proof.'),
    ('attention', 'attention', 'Transformer 架构是否依赖循环和卷积？', [1], 'PDF abstract explicitly describes its architecture.'),
    ('adaptive', 'adaptive', 'Adaptive-RAG 如何依据查询复杂度选择策略？', [1], 'PDF abstract describes query-complexity-based strategy selection.'),
    ('rtdetr', 'rtdetr', 'RT-DETR 如何在无需重新训练的情况下调整推理速度？', [1], 'PDF abstract describes adjusting decoder layers.'),
]
HEADER = re.compile(r'^={24} chunk (\d+) page (\d+) blocks (\[[^\n]*?\]) overlap (\d+) length (\d+) headings .* ={24}\n', re.M)


def load_chunks(path):
    text = path.read_text(encoding='utf-8')
    matches = list(HEADER.finditer(text))
    chunks = []
    for i, m in enumerate(matches):
        length = int(m.group(5))
        content = text[m.end():m.end()+length]
        if len(content) != length or (i+1 < len(matches) and m.end()+length > matches[i+1].start()):
            raise ValueError('invalid snapshot chunk length')
        chunks.append({'chunk_id': f'{path.stem}:{m.group(1)}', 'chunk_index': int(m.group(1)),
                       'page': int(m.group(2)), 'content': content,
                       'source_blocks': m.group(3), 'overlap_chars': int(m.group(4))})
    if not chunks or [c['chunk_index'] for c in chunks] != list(range(len(chunks))):
        raise ValueError('invalid snapshot chunk sequence')
    return chunks


def ranked(chunks, matrix, query, k=3):
    scores = matrix @ query
    order = sorted(range(len(chunks)), key=lambda i: (-float(scores[i]), i))[:k]
    return [{**chunks[i], 'similarity': float(scores[i])} for i in order]


def save(path, report):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def main(source):
    source = Path(source).resolve()
    if not (source / 'results.json').is_file():
        raise FileNotFoundError(f'Snapshot results.json not found in {source}; run chunk_comparison_experiment.py first')
    import numpy as np
    import pymupdf
    import torch
    from sentence_transformers import SentenceTransformer
    config = dotenv_values(ROOT / '.env')
    # The offline phase makes no use of the key or endpoint.
    model_name = (config.get('LLM_MODEL') or 'deepseek-chat').strip()
    threshold = float(config.get('QA_MIN_SIMILARITY') or '0.35')
    report_source = json.loads((source / 'results.json').read_text(encoding='utf-8'))
    docs = {d['name']: d for d in report_source['documents']}
    report = {'status': 'running', 'source_snapshot': str(source), 'notes': [
        'Physical PDF pages 1–7 only, fixed identical scope per scheme; no DB or production index.',
        'Snapshot source length checked; original PDF SHA256 verified. Source snapshot retains chunk text and page/block mapping; not a citation or bbox reconstruction.',
        'Independent PDF evidence page labels are hypotheses to inspect, not automatic correctness labels.',
        'Top3 normalized cosine, same question/document/scope. Non-overview threshold applied to top1; same real build_prompt and configured model/temperature/timeout.',
        'No overview questions: production overview uses top8 plus anchors and no threshold; this experiment does not reproduce that path.',
        'Candidate evidence is retrieved chunk content, not generated citations. No answer attribution, bbox, _build_citations or production DB retrieval is reproduced.',
        'Equal top3 budget is not equal character/token budget; C has extra sentence embedding cost. Model load excluded from per-query time. Full documents, production ingestion and end-to-end SLA not reproduced.',
        'PDF extraction and alternative sentence separators can damage original formatting; equations may be unusable. No automatic correctness labels.'
    ], 'threshold': threshold, 'model': model_name, 'questions': [], 'documents': {}, 'results': []}
    out = ROOT / 'snapshots' / ('retrieval_comparison_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    out.mkdir(parents=True, exist_ok=False)
    dest = out / 'results.json'
    save(dest, report)
    for name, doc in docs.items():
        p = ROOT / doc['file']
        if hashlib.sha256(p.read_bytes()).hexdigest() != doc['sha256']:
            raise RuntimeError('Source PDF hash differs from snapshot: ' + name)
        with pymupdf.open(p) as pdf:
            report['documents'][name] = {'pdf': doc['file'], 'sha256': doc['sha256'],
                'pages_examined': doc['pages_examined'], 'pdf_pages': len(pdf),
                'extraction_seconds_snapshot': doc['extraction_seconds'],
                'sentence_embedding_seconds_snapshot': doc.get('embedding_seconds'),
                'partition_seconds_snapshot': {s: doc['schemes'][s]['partition_seconds'] for s in SCHEMES}}
    for qid, name, question, pages, basis in QUESTIONS:
        if RAG.is_overview_question(question):
            raise RuntimeError('Overview question must not be evaluated as normal top3: ' + qid)
        with pymupdf.open(ROOT / docs[name]['file']) as pdf:
            source_pages = [{'page': page, 'text': pdf[page-1].get_text('text', sort=False)} for page in pages]
        report['questions'].append({'id': qid, 'document': name, 'question': question,
                                    'independent_evidence_pages': pages, 'evidence_basis': basis,
                                    'source_page_raw_extraction': source_pages,
                                    'overview': False, 'term_input': RAG.is_term_input(question)})
    print('Loading cached BGE-M3', flush=True)
    t = time.perf_counter()
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    model = SentenceTransformer('BAAI/bge-m3', device=device, local_files_only=True)
    report['embedding_model'] = {'name': 'BAAI/bge-m3', 'device': device, 'load_seconds': time.perf_counter()-t}
    def encode(texts):
        return model.encode(texts, batch_size=8, normalize_embeddings=True, show_progress_bar=False, convert_to_numpy=True)
    t = time.perf_counter()
    queries = encode([q[2] for q in QUESTIONS])
    report['query_embedding_batch_seconds'] = time.perf_counter()-t
    save(dest, report)
    for name in docs:
        relevant = [(i, q) for i, q in enumerate(QUESTIONS) if q[1] == name]
        if not relevant:
            continue
        for scheme in SCHEMES:
            chunks = load_chunks(source / f'{name}_{scheme}.txt')
            if len(chunks) != docs[name]['schemes'][scheme]['chunks']:
                raise RuntimeError('Snapshot count mismatch')
            t = time.perf_counter()
            matrix = encode([c['content'] for c in chunks])
            if device == 'cuda': torch.cuda.synchronize()
            embedding_seconds = time.perf_counter()-t
            report['documents'][name].setdefault('chunk_embedding_seconds', {})[scheme] = embedding_seconds
            for i, question in relevant:
                qid, _, text, _, _ = question
                t = time.perf_counter()
                found = ranked(chunks, matrix, queries[i])
                search_seconds = time.perf_counter()-t
                row = {'question_id': qid, 'document': name, 'scheme': scheme, 'hits': found,
                       'search_seconds': search_seconds, 'context_characters': sum(len(c['content']) for c in found),
                       'threshold_passed': found[0]['similarity'] >= threshold,
                       'answer': None, 'answer_status': 'pending', 'citation_candidates': 'top3 hits, not actual citations'}
                report['results'].append(row)
                save(dest, report)
                if not row['threshold_passed']:
                    row.update(answer=RAG.NO_ANSWER, answer_status='threshold_rejection', llm_seconds=0)
                else:
                    messages = RAG.build_prompt(text, found, overview=False, term_input=RAG.is_term_input(text))
                    row['answer_status'] = 'blocked_pending_privacy_review'
                save(dest, report)
    report['status'] = 'complete'
    save(dest, report)
    print('OUTPUT', out, flush=True)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot_dir', type=Path, help='chunk comparison snapshot directory')
    args = parser.parse_args()
    main(args.snapshot_dir)
