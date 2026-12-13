#!/usr/bin/env python3
"""Full-paper, in-memory baseline vs A experiment; separate output per run."""
import os
os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
import sys, json, time, hashlib
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
from dotenv import dotenv_values
from app.services import RAG, llm_client, chunker, pdf_extractor
from chunk_comparison_experiment import make_units, page_paragraphs, partition, normalize
from retrieval_comparison_experiment import ranked, save
from retrieval_comparison_answers import check_private

DOCS = {'rewrite':'data/baseline/query-rewriting/query-rewriting.pdf', 'adaptive':'data/baseline/adaptive-rag/adaptive-rag.pdf', 'rtdetr':'data/baseline/rt-detr/rt-detr.pdf', 'attention':'data/attention.pdf'}
# Short verbatim fragments verified in source PDF, whitespace normalized, before indexing.
QUESTIONS = [
 ('rewrite_pipeline','rewrite','Rewrite-Retrieve-Read 的三个步骤分别是什么？',[(4,'Our pipeline consists of three steps.'),(4,'Query rewrite: generate a query')]),
 ('rewrite_warmup','rewrite','可训练查询重写器的预热数据是如何生成和筛选的？',[(4,'we prompt the LLM to'),(4,'that get correct predictions from the LLM reader')]),
 ('rewrite_cross','rewrite','可训练重写器如何用强化学习优化，奖励又包含什么？',[(4,'We adopt Proximal Policy'),(5,'KL-divergence regularization is added')]),
 ('rewrite_reward','rewrite','在开放域问答实验中，强化学习的奖励由哪些指标组成？',[(6,'The total reward is a weighted sum'),(6,'of EM, F1, and Hit.')]),
 ('adaptive_labels','adaptive','Adaptive-RAG 的分类器对应哪三种检索次数？',[(8,'not performing retrieval, performing re-'),(8,'trieval only once, and performing retrieval multiple')]),
 ('adaptive_datasets','adaptive','Adaptive-RAG 使用了哪些多跳问答数据集？',[(6,'MuSiQue'),(6,'HotpotQA'),(6,'2WikiMultiHopQA')]),
 ('rtdetr_ablation','rtdetr','RT-DETR 的查询选择消融实验中，两种方法的 AP 分别是多少？',[(8,'48.7% AP vs 47.9% AP')]),
 ('attention_position','attention','Transformer 为什么加入位置编码，采用了什么函数？',[(6,'Since our model contains no recurrence and no convolution'),(6,'we use sine and cosine functions of different frequencies')]),
]

def main():
 import numpy as np, pymupdf, torch
 from sentence_transformers import SentenceTransformer
 config=dotenv_values(ROOT/'.env'); key=(config.get('DEEPSEEK_API_KEY') or '').strip(); model_name=(config.get('LLM_MODEL') or 'deepseek-chat').strip(); threshold=float(config.get('QA_MIN_SIMILARITY') or 0.35)
 base=(config.get('DEEPSEEK_BASE_URL') or 'https://api.deepseek.com').strip().rstrip('/'); u=urlparse(base)
 if not key or u.scheme!='https' or u.hostname!='api.deepseek.com' or u.port not in (None,443) or u.username or u.password or u.query or u.fragment or u.path not in ('','/v1'): raise RuntimeError('Missing key or unapproved endpoint')
 os.environ['DEEPSEEK_BASE_URL']=base
 out=ROOT/'snapshots'/('retrieval_additional_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')); out.mkdir(parents=True)
 dest=out/'results.json'; report={'status':'preparing','documents':{},'questions':[],'results':[],'model':model_name,'threshold':threshold,'api_calls_new':0,'notes':['Full physical PDF pages including references, same document scope for both schemes; no production DB.','top3 normalized cosine, same question and model; threshold and build_prompt match non-overview business path.','Source PDF excerpts independent of retrieval; evidence hit means literal fragment match, not answer correctness; chunk source pages are not generated citations.','A uses whole-sentence overlap up to 100 characters; baseline uses previous tail up to 100 characters. Equal top3 is not equal context length.','Extraction may break words, reading order, tables and equations. One model sample per question and scheme; no statistical generalization.']}; save(dest,report)
 for qid, doc, text, evidence in QUESTIONS:
  if RAG.is_overview_question(text): raise ValueError('overview path '+qid)
  with pymupdf.open(ROOT/DOCS[doc]) as pdf:
   items=[]
   for page, fragment in evidence:
    raw=pdf[page-1].get_text('text',sort=False)
    if normalize(fragment) not in normalize(raw): raise ValueError('source evidence missing '+qid+' '+fragment)
    items.append({'page':page,'quote':fragment})
  report['questions'].append({'id':qid,'document':doc,'question':text,'term_input':RAG.is_term_input(text),'evidence':items})
 save(dest,report)
 device='cuda' if torch.cuda.is_available() else 'cpu'; print('Loading local model',device,flush=True)
 model=SentenceTransformer('BAAI/bge-m3',device=device,local_files_only=True); report['embedding_model']={'name':'BAAI/bge-m3','device':device}
 def enc(x): return model.encode(x,batch_size=8,normalize_embeddings=True,show_progress_bar=False,convert_to_numpy=True)
 queries=enc([q[2] for q in QUESTIONS])
 for name,rel in DOCS.items():
  print('Indexing',name,flush=True); path=ROOT/rel; blocks,total=pdf_extractor.extract_blocks(str(path)); report['documents'][name]={'pdf':rel,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'pages_examined':total,'pdf_pages':total,'chunks':{}}
  raw=chunker.build_chunks(blocks); schemes={'baseline':[{'page':c['page'],'content':c['content']} for c in raw], 'A':[]}
  for page in range(1,total+1):
   units=make_units(page_paragraphs([b for b in blocks if b['page']==page],with_paragraph_numbers=True))
   for c in partition(units,'A'): schemes['A'].append({'page':page,'content':c['content']})
  for scheme,chunks in schemes.items():
   for i,c in enumerate(chunks): c.update(chunk_id=f'{name}:{scheme}:{i}',chunk_index=i)
   report['documents'][name]['chunks'][scheme]=len(chunks); matrix=enc([c['content'] for c in chunks]);
   for i,q in enumerate(QUESTIONS):
    if q[1]!=name: continue
    hits=ranked(chunks,matrix,queries[i]); evidence=report['questions'][i]['evidence']
    coverage=[{'page':e['page'],'quote':e['quote'],'hit_ranks':[j+1 for j,h in enumerate(hits) if h['page']==e['page'] and normalize(e['quote']) in normalize(h['content'])]} for e in evidence]
    row={'question_id':q[0],'document':name,'scheme':scheme,'hits':hits,'evidence_fragment_matches':coverage,'context_characters':sum(len(h['content']) for h in hits),'threshold_passed':hits[0]['similarity']>=threshold,'answer':None,'answer_status':'pending'}
    if not row['threshold_passed']: row.update(answer=RAG.NO_ANSWER,answer_status='threshold_rejection')
    report['results'].append(row); save(dest,report)
 report['status']='answering'; save(dest,report); questions={q['id']:q for q in report['questions']}
 for row in report['results']:
  if not row['threshold_passed']: continue
  q=questions[row['question_id']]; messages=RAG.build_prompt(q['question'],row['hits'],overview=False,term_input=q['term_input'])
  if not check_private(messages,key): report['status']='stopped_privacy_uncertainty'; row['answer_status']='blocked_possible_private_data'; save(dest,report); print('STOP privacy',row['question_id'],flush=True); return
  print('Calling DeepSeek',row['question_id'],row['scheme'],flush=True); row['answer_status']='call_in_progress'; report['api_calls_new']+=1; save(dest,report); t=time.perf_counter()
  try: answer,usage=llm_client.chat(messages,timeout=llm_client.DEFAULT_TIMEOUT,api_key=key,model=model_name)
  except Exception as exc: row.update(answer_status='api_error',error_type=type(exc).__name__,llm_seconds=time.perf_counter()-t); report['status']='stopped_on_api_error'; save(dest,report); print('STOP',type(exc).__name__,flush=True); return
  row.update(answer=answer,usage=usage,llm_seconds=time.perf_counter()-t,answer_status='model_answer'); save(dest,report)
 report['status']='complete'; save(dest,report); print('OUTPUT',dest,flush=True)
if __name__=='__main__': main()
