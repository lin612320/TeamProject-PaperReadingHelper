#!/usr/bin/env python3
"""Read-only production retrieval plus paired old/new prompts for casual questions.

Run inside the AI container. Output is JSON lines with retrieved context and answers.
The model and threshold come from the container environment; no database writes.
"""
import json
import os
import time
from urllib.parse import urlparse
from app.db.connection import get_connection
from app.services import RAG, llm_client

BASELINE = ('你是严谨的论文阅读助手。只依据以下原文作答，不要使用原文之外的知识，也不要编造或推测。\n'
            '回答前先判断：原文片段是否直接包含回答问题所需的信息。'
            '如果只是字面相关、但没有给出答案，同样算未涉及。\n'
            '未涉及时只输出这一句话，不要补充解释：本文未涉及该内容\n回答使用中文，简洁准确。')
CANDIDATE = ('你是严谨的论文阅读助手。只依据以下原文作答，不要使用原文之外的知识，也不要编造或推测。\n'
             '认真区分肯定和否定，原文能够直接判断的问题应给出判断及依据。'
             '如果问题包含多个部分，原文只支持其中一部分，先回答有依据的部分，'
             '并说明其余部分无法从当前提供的片段确认，不要因部分信息缺失而全部拒答。'
             '部分回答时不要使用“本文未涉及该内容”这句话。\n'
             '如果只是字面相关、但没有给出答案，或所有问题部分均无依据，'
             '只输出这一句话，不要补充解释：本文未涉及该内容\n回答使用中文，简洁准确。')
CASES = [
 ('T01','attention','这篇论文主要讲了什么？','overview'),
 ('T02','attention','能不能概括一下作者的主要贡献？','overview'),
 ('T03','attention','作者想解决什么问题？','overview'),
 ('T04','adaptive','这篇文章主要讲了啥？','overview'),
 ('T05','adaptive','帮我总结一下这篇论文的核心思路。','overview'),
 ('T06','adaptive','这篇论文有什么创新点？','overview'),
 ('T07','attention','Transformer 是不是完全不用循环网络？','positive'),
 ('T08','attention','这个模型怎么处理词的先后顺序？','positive'),
 ('T09','attention','它翻译德语的效果大概怎么样？','positive'),
 ('T10','attention','除了翻译，作者还拿它干了啥？','positive'),
 ('T11','attention','多头注意力有啥用？','positive'),
 ('T12','attention','论文里 attention 是什么意思？','positive'),
 ('T13','adaptive','这个方法是不是每次都会去查资料？','positive'),
 ('T14','adaptive','它怎么决定该用哪种方法回答？','positive'),
 ('T15','adaptive','它用什么方法检索外部资料？','positive'),
 ('T16','adaptive','它怎么判断回答对没对？','positive'),
 ('T17','adaptive','论文里都拿哪些数据做了测试？','positive'),
 ('T18','adaptive','复杂的问题要怎么处理，简单的问题也一样吗？','positive'),
 ('T19','attention','这篇论文说火星土壤含多少铁？','negative'),
 ('T20','adaptive','作者教了怎么做草莓蛋糕吗？','negative'),
]


def main():
    key = os.getenv('DEEPSEEK_API_KEY', '').strip()
    base = os.getenv('DEEPSEEK_BASE_URL', 'https://api.deepseek.com').strip().rstrip('/')
    u = urlparse(base)
    if not key or u.scheme != 'https' or u.hostname != 'api.deepseek.com' or u.port not in (None, 443) or u.username or u.password or u.query or u.fragment or u.path not in ('', '/v1'):
        raise RuntimeError('Missing key or unapproved endpoint')
    model = llm_client.model_name()
    threshold = float(os.getenv('QA_MIN_SIMILARITY', '0.35'))
    with get_connection() as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        papers = conn.execute('select id, title, filename from papers').fetchall()
    for n, (case_id, needle, question, kind) in enumerate(CASES):
        matches = [p for p in papers if needle in (str(p[1] or '') + ' ' + str(p[2] or '')).lower()]
        if len(matches) != 1:
            raise RuntimeError('Paper match not unique: ' + case_id)
        overview = RAG.is_overview_question(question)
        term = not overview and RAG.is_term_input(question)
        start = time.perf_counter()
        hits = RAG.search_overview_chunks(matches[0][0], question, top_k=8) if overview else RAG.search_chunks(matches[0][0], question, top_k=3)
        retrieval_seconds = time.perf_counter() - start
        branch = 'overview' if overview else ('term' if term else 'ordinary')
        for variant in (('before', 'after') if n % 2 == 0 else ('after', 'before')):
            row = {'id': case_id, 'paper': needle, 'question': question, 'expected_kind': kind, 'branch': branch,
                   'variant': variant, 'model': model, 'threshold': threshold, 'retrieval_seconds_shared': retrieval_seconds,
                   'hits': [{'page': h['page'], 'chunk_index': h['chunk_index'], 'similarity': h['similarity'], 'content': h['content']} for h in hits]}
            if not hits or (not overview and hits[0]['similarity'] < threshold):
                row.update(status='threshold_rejection', answer=RAG.NO_ANSWER)
            else:
                messages = RAG.build_prompt(question, hits, overview=overview, term_input=term)
                if branch == 'ordinary':
                    messages[0]['content'] = BASELINE if variant == 'before' else CANDIDATE
                start = time.perf_counter()
                try:
                    answer, usage = llm_client.chat(messages, timeout=60, api_key=key, base_url=base, model=model)
                    row.update(status='ok', answer=answer, usage=usage, answer_seconds=time.perf_counter()-start)
                except Exception as exc:
                    row.update(status='error', error_type=type(exc).__name__, answer_seconds=time.perf_counter()-start)
            print(json.dumps(row, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
