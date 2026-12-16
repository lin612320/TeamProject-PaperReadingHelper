#!/usr/bin/env python3
"""Complete an existing offline retrieval snapshot with authorized DeepSeek calls.

No production DB. Stops on privacy uncertainty or first API error; never retries.
Previously completed matching calls may be reused to avoid duplicate expenditure.
"""
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import dotenv_values
from app.services import RAG, llm_client


def save(path, report):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def check_private(messages, key):
    text = '\n'.join(m['content'] for m in messages)
    # Detect local user identifiers and secrets, without printing or persisting them.
    forbidden = [key, os.getenv('USERPROFILE', ''), os.getenv('HOME', ''),
                 os.getenv('HOMEPATH', ''), os.getenv('USERNAME', '')]
    for value in forbidden:
        value = value.strip()
        if len(value) >= 4 and value.casefold() in text.casefold():
            return False
    # Fail closed for possible credentials. Public paper contact details are not
    # treated as the user's private data, per their clarification.
    if re.search(r'(?i)\b(?:bearer\s+[a-z0-9._-]{12,}|sk-[a-z0-9_-]{12,}|(?:api[_ -]?key|password|secret)\s*[:=]\s*\S+)', text):
        return False
    return True


def main():
    if len(sys.argv) not in (2, 3):
        raise SystemExit('usage: retrieval_comparison_answers.py SNAPSHOT/results.json [OLD/results.json]')
    path = Path(sys.argv[1]).resolve()
    report = json.loads(path.read_text(encoding='utf-8'))
    if report.get('status') != 'complete' or len(report['results']) != len(report['questions']) * 4:
        raise RuntimeError('Offline snapshot incomplete; refusing calls')
    if any(r.get('answer_status') not in ('blocked_pending_privacy_review', 'threshold_rejection') for r in report['results']):
        raise RuntimeError('Snapshot already contains answers or an attempted call; refusing replay')
    config = dotenv_values(ROOT / '.env')
    key = (config.get('DEEPSEEK_API_KEY') or '').strip()
    model = (config.get('LLM_MODEL') or 'deepseek-chat').strip()
    base = (config.get('DEEPSEEK_BASE_URL') or 'https://api.deepseek.com').strip().rstrip('/')
    u = urlparse(base)
    if not key or u.scheme != 'https' or u.hostname != 'api.deepseek.com' or u.port not in (None, 443) or u.username or u.password or u.query or u.fragment or u.path not in ('', '/v1'):
        raise RuntimeError('Missing key or non-DeepSeek HTTPS endpoint')
    if model != report['model']:
        raise RuntimeError('Configured model differs from offline snapshot')
    os.environ['DEEPSEEK_BASE_URL'] = base
    old = {}
    if len(sys.argv) == 3:
        prev = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
        if prev.get('model') != model or prev.get('threshold') != report['threshold']:
            raise RuntimeError('Previous call configuration mismatch')
        old = {(r['question_id'], r['scheme']): r for r in prev['results'] if r['answer_status'] == 'model_answer'}
    questions = {q['id']: q for q in report['questions']}
    report['status'] = 'answering'
    report['notes'].append('Existing completed answers reused only when exact original chunk contents, order and question match; other calls are new. Public author contacts are treated as authorized paper text. Local privacy check is heuristic, not proof of absent private data.')
    report['api_calls_new'] = 0
    save(path, report)
    for row in report['results']:
        if not row['threshold_passed']:
            continue
        q = questions[row['question_id']]
        messages = RAG.build_prompt(q['question'], row['hits'], overview=False, term_input=q['term_input'])
        if not check_private(messages, key):
            row['answer_status'] = 'blocked_possible_private_data'
            report['status'] = 'stopped_privacy_uncertainty'
            save(path, report)
            print('STOP privacy uncertainty', row['question_id'], row['scheme'], flush=True)
            return
        prior = old.get((row['question_id'], row['scheme']))
        # Old question list and message flags must also match; same source PDF and
        # scheme alone are not enough to prove the request was the same.
        prior_q = next((x for x in prev['questions'] if x['id'] == q['id']), None) if prior else None
        if prior and prior_q and prior_q['question'] == q['question'] and prior_q['term_input'] == q['term_input'] and [h['content'] for h in prior['hits']] == [h['content'] for h in row['hits']] and [h['page'] for h in prior['hits']] == [h['page'] for h in row['hits']]:
            for field in ('answer', 'usage', 'llm_seconds'):
                row[field] = prior.get(field)
            row['answer_status'] = 'reused_model_answer'
            save(path, report)
            continue
        print('Calling DeepSeek', row['document'], row['scheme'], row['question_id'], flush=True)
        row['answer_status'] = 'call_in_progress'
        report['api_calls_new'] += 1
        save(path, report)
        t = time.perf_counter()
        try:
            answer, usage = llm_client.chat(messages, timeout=llm_client.DEFAULT_TIMEOUT, api_key=key, model=model)
        except Exception as exc:
            row.update(answer_status='api_error', error_type=type(exc).__name__, llm_seconds=time.perf_counter()-t)
            report['status'] = 'stopped_on_api_error'
            save(path, report)
            print('STOP', type(exc).__name__, flush=True)
            return
        row.update(answer=answer, answer_status='model_answer', usage=usage, llm_seconds=time.perf_counter()-t)
        save(path, report)
    report['status'] = 'complete'
    save(path, report)
    print('OUTPUT', path, flush=True)

if __name__ == '__main__':
    main()
