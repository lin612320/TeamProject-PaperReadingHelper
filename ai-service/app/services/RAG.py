"""论文问答：检索 → Prompt → 大模型 → 答案与引用（#19）。"""

import os
import re
import time

from app.db.chunks import vector_to_string
from app.db.connection import get_connection
from app.services import llm_client
from app.services.embedder import embed_texts

NO_ANSWER = "本文未涉及该内容"
MAX_TOTAL_SECONDS = 24          # 契约上限 25 秒，留 1 秒余量

# #84 概览类问题：放宽召回，并保证摘要/首段/末段进入上下文
OVERVIEW_TOP_K = 8
OVERVIEW_ANCHOR_LIMIT = 2
OVERVIEW_CONCLUSION_LIMIT = 2

OVERVIEW_ZH_PATTERNS = (
    "讲了什么", "讲了啥", "讲的是什么", "主要讲", "主要内容", "概括",
    "总结", "概述", "简介", "贡献", "创新点", "解决什么问题",
    "解决了什么", "解决的问题", "研究问题", "研究什么问题",
    "主要研究什么", "研究目标", "核心问题", "用了什么数据",
    "什么数据集", "结论",
)

OVERVIEW_EN_PATTERNS = (
    "what is this paper about", "what's this paper about",
    "what is the paper about", "what does this paper",
    "what is it about", "main contribution", "contributions",
    "summarize", "summary", "overview", "what problem",
    "what dataset", "conclusion", "key findings",
)

TERM_EXPLANATION_PREFIXES = (
    "解释一下文中出现的", "解释文中出现的", "说明一下文中出现的",
    "说明文中出现的", "解释一下", "解释", "说明一下", "说明",
    "define ", "explain ",
)
TERM_QUESTION_MARKERS = (
    "?", "？", "吗", "呢", "什么", "怎么", "如何", "为什么", "是否",
    "哪些", "多少", "能否", "可否", "是不是", "怎样", "何时", "哪里",
    "what ", "how ", "why ", "which ", "whether ",
)


def is_term_input(question):
    """识别术语/短语及简短的术语解释请求，不接管常规问句。"""
    text = (question or "").strip().lower()
    if not text or len(text) > 48:
        return False

    for prefix in TERM_EXPLANATION_PREFIXES:
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
            break

    if not text or any(marker in text for marker in TERM_QUESTION_MARKERS):
        return False

    # 短中文术语/短语；同时允许混合中英文缩写。
    han_chars = re.findall(r"[㐀-鿿]", text)
    latin_terms = re.findall(r"[a-z0-9]+(?:[-_/][a-z0-9]+)*", text)
    return len(han_chars) <= 16 and len(latin_terms) <= 5


class QaError(Exception):
    """问答链路异常。

    契约:
        code 使用内部错误码，路由层据此返回 HTTP 状态码。
    """

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message

def _reading_order_expr(cur):
    """契约 1.3.0 的 reading_order 由 P6 加列；缺列时返回 NULL，避免整条 SQL 失败。"""
    cur.execute(
        "select 1 from information_schema.columns "
        "where table_name = 'chunks' and column_name = 'reading_order'"
    )
    return "reading_order" if cur.fetchone() is not None else "NULL::int"


def _row_to_chunk(row):
    return {
        "chunk_id": row[0],
        "chunk_index": row[1],
        "page": row[2],
        "content": row[3],
        "bbox_x0": row[4],
        "bbox_y0": row[5],
        "bbox_x1": row[6],
        "bbox_y1": row[7],
        "bbox_mode": row[8],
        "reading_order": row[9],
        "similarity": float(row[10]),
    }


def _add_block_spans(cur, chunks):
    """按冻结契约读取多框；旧库或没有可用坐标时保留单框回退。"""
    if not chunks:
        return chunks
    cur.execute("select to_regclass('chunk_block')")
    if cur.fetchone()[0] is None:
        return chunks
    by_id = {}
    for chunk in chunks:
        by_id.setdefault(chunk["chunk_id"], []).append(chunk)
    cur.execute(
        "select chunk_id, page, bbox_x0, bbox_y0, bbox_x1, bbox_y1, bbox_mode "
        "from chunk_block where chunk_id = any(%s) order by chunk_id, block_index",
        (list(by_id),),
    )
    for chunk_id, page, x0, y0, x1, y1, mode in cur.fetchall():
        if any(value is None for value in (page, x0, y0, x1, y1)):
            continue
        for chunk in by_id[chunk_id]:
            chunk.setdefault("spans", []).append({
                "page": page, "bboxX0": x0, "bboxY0": y0,
                "bboxX1": x1, "bboxY1": y1, "bboxMode": mode,
            })
    return chunks


def search_chunks(paper_id, question, top_k=3):
    """把问题转向量，在该论文的 chunks 里取最相关的 top_k 段。"""
    try:
        vectors = embed_texts([question], show_progress_bar=False)
    except Exception as e:
        raise QaError("EMBEDDING_FAILED", "问题向量化失败: " + str(e))

    query_vector = vector_to_string(vectors[0])
    with get_connection() as conn:
        with conn.cursor() as cur:
            order_expr = _reading_order_expr(cur)
            cur.execute(
                "select id, chunk_index, page, content, "
                "bbox_x0, bbox_y0, bbox_x1, bbox_y1, bbox_mode, "
                + order_expr + " as reading_order, "
                "1 - (embedding <=> %s::vector) as similarity "
                "from chunks where paper_id = %s "
                "order by embedding <=> %s::vector limit %s",
                (query_vector, paper_id, query_vector, top_k),
            )
            chunks = [_row_to_chunk(row) for row in cur.fetchall()]
            return _add_block_spans(cur, chunks)


def is_overview_question(question):
    """判断是不是“讲了什么/贡献/数据/结论”这类概览题。"""
    text = (question or "").strip().lower().replace("’", "'")
    if text == "":
        return False
    if any(pattern in text for pattern in OVERVIEW_ZH_PATTERNS):
        return True
    return any(pattern in text for pattern in OVERVIEW_EN_PATTERNS)


def _fetch_anchor_chunks(paper_id, limit=OVERVIEW_ANCHOR_LIMIT):
    """取首段、摘要附近段、末段，作为概览题的固定上下文。"""
    with get_connection() as conn:
        with conn.cursor() as cur:
            order_expr = _reading_order_expr(cur)
            base = (
                "select id, chunk_index, page, content, "
                "bbox_x0, bbox_y0, bbox_x1, bbox_y1, bbox_mode, "
                + order_expr + " as reading_order, 0.0 as similarity "
                "from chunks where paper_id = %s "
            )

            cur.execute(base + "order by chunk_index asc limit %s",
                        (paper_id, limit))
            first = [_row_to_chunk(row) for row in cur.fetchall()]

            cur.execute(base + "order by chunk_index desc limit %s",
                        (paper_id, limit))
            last = [_row_to_chunk(row) for row in reversed(cur.fetchall())]

            cur.execute(
                base + "and (content ilike %s or content ilike %s) "
                "order by chunk_index asc limit %s",
                (paper_id, "%abstract%", "%摘要%", limit),
            )
            abstract = [_row_to_chunk(row) for row in cur.fetchall()]

            _add_block_spans(cur, first + abstract + last)

    return first, abstract, last


def is_conclusion_question(question):
    """概览题中要求依据论文结论作答的子类。"""
    text = (question or "").strip().lower()
    return any(pattern in text for pattern in ("结论", "conclusion", "key findings"))


def _fetch_conclusion_chunks(paper_id, limit=OVERVIEW_CONCLUSION_LIMIT):
    """取论文中标题或正文明确包含 Conclusion/结论 的片段，供结论题锚定。"""
    with get_connection() as conn:
        with conn.cursor() as cur:
            order_expr = _reading_order_expr(cur)
            cur.execute(
                "select id, chunk_index, page, content, "
                "bbox_x0, bbox_y0, bbox_x1, bbox_y1, bbox_mode, "
                + order_expr + " as reading_order, 0.0 as similarity "
                "from chunks where paper_id = %s "
                "and (content ilike %s or content ilike %s or content ilike %s) "
                "order by chunk_index asc limit %s",
                (paper_id, "%conclusion%", "%concluding remarks%", "%结论%", limit),
            )
            chunks = [_row_to_chunk(row) for row in cur.fetchall()]
            return _add_block_spans(cur, chunks)


def search_overview_chunks(paper_id, question, top_k=OVERVIEW_TOP_K):
    """概览题：优先保留结构锚点，同时为引用保留 dense 相关度排序。"""
    dense = search_chunks(paper_id, question, top_k)
    first, abstract, last = _fetch_anchor_chunks(paper_id)
    conclusion = (
        _fetch_conclusion_chunks(paper_id)
        if is_conclusion_question(question) else []
    )

    merged = []
    by_id = {}
    groups = (
        (first, 0),
        (abstract, 0),
        (conclusion, 2),
        (last, 0),
        (dense, 1),
    )
    for group, citation_priority in groups:
        for chunk in group:
            chunk_id = chunk["chunk_id"]
            existing = by_id.get(chunk_id)
            if existing is not None:
                existing["similarity"] = max(
                    existing["similarity"], chunk["similarity"]
                )
                existing["_citation_priority"] = max(
                    existing["_citation_priority"], citation_priority
                )
                continue

            chunk["_citation_priority"] = citation_priority
            by_id[chunk_id] = chunk
            merged.append(chunk)
            if len(merged) >= top_k:
                return merged
    return merged


def build_prompt(question, chunks, overview=False, term_input=False):
    """把检索片段和问题拼成 Prompt。"""
    parts = []
    for i in range(len(chunks)):
        chunk = chunks[i]
        parts.append("[片段%d｜第%d页]\n%s" % (i + 1, chunk["page"], chunk["content"]))

    if overview:
        system = (
            "你是严谨的论文阅读助手。用户问的是论文的整体内容。"
            "请综合给出的摘要、首段、末段和相关片段，用中文概括："
            "1) 论文主题和要解决的问题；2) 主要贡献或方法；"
            "3) 使用的数据或实验；4) 结论。"
            "只依据原文，不要使用原文之外的知识，不要编造或推测。"
            "如果片段不足以回答，仍然只输出这一句话，不要补充解释：本文未涉及该内容\n"
            "回答使用中文，简洁准确。"
        )
    elif term_input:
        system = (
            "你是严谨的论文阅读助手。用户输入的是术语、短语或简短的术语解释请求，"
            "请将其理解为‘请解释该术语在本文中的含义’，用中文给出定义式回答。"
            "优先依据给出的论文片段解释；可以解释片段明确支持的内容，不要因为问题简短或没有问号就直接拒答。"
            "不得使用原文之外的论文事实，不要编造。若片段只支持部分解释，说明哪些内容无法从当前片段确认；"
            "只有片段确实没有相关依据时，才只输出这一句话：本文未涉及该内容。"
            "回答后可简短邀请用户继续询问更具体的问题。"
        )
    else:
        system = (
            "你是严谨的论文阅读助手。只依据以下原文作答，不要使用原文之外的知识，也不要编造或推测。\n"
            "认真区分肯定和否定，原文能够直接判断的问题应给出判断及依据。"
            "如果问题包含多个部分，原文只支持其中一部分，先回答有依据的部分，"
            "并说明其余部分无法从当前提供的片段确认，不要因部分信息缺失而全部拒答。"
            "部分回答时不要使用“本文未涉及该内容”这句话。\n"
            "如果只是字面相关、但没有给出答案，或所有问题部分均无依据，"
            "只输出这一句话，不要补充解释：本文未涉及该内容\n"
            "回答使用中文，简洁准确。"
        )

    user = "原文片段：\n" + "\n\n".join(parts) + "\n\n用户问题：" + question
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]

_SNIPPET_LIMIT = 200
_ABBREVIATIONS = frozenset({"e.g.", "i.e.", "et al.", "fig.", "eq.", "dr.",
                            "mr.", "mrs.", "prof.", "vs.", "etc."})


def _sentence_ends(text):
    """查找中英文句末；跳过常见缩写、数字小数和英文缩写词。"""
    ends = []
    for match in re.finditer(r"[。！？!?]|\.(?=\s|$)", text):
        pos = match.start()
        if text[pos] == ".":
            prefix = text[:pos + 1].lower()
            if any(prefix.endswith(word) for word in _ABBREVIATIONS):
                continue
            if re.search(r"(?:\b[A-Za-z]\.){1,}$", text[:pos + 1]):
                continue
        ends.append(match.end())
    return ends


def _is_prose(text):
    """排除明显的标题、公式、表格行；只使用原文，不改写。"""
    value = text.strip()
    if not value:
        return False
    if re.match(r"^(?:table|figure|fig\.|equation|算法|表|图)\s*\d", value, re.I):
        return False
    if re.match(r"^[*∗†‡#]|^(?:work done|corresponding author|equal contribution|"
                r"code is available|simple query|straightforward query|complex query)\b", value, re.I):
        return False
    if re.search(r"https?://|www\.", value, re.I):
        return False
    if re.match(r"^(?:\d+(?:\.\d+)*\s+)?(?:abstract|introduction|conclusion|references|摘要|结论)\s*$", value, re.I):
        return False
    letters = sum(ch.isalpha() for ch in value)
    if letters < 8 or letters / len(value) < 0.35:
        return False
    if len(re.findall(r"\d+(?:\.\d+)?%?", value)) >= 3 and letters / len(value) < 0.6:
        return False
    return True


def _citation_snippet(content):
    """选原文中不超过 200 字的完整句子或段落；无可靠候选返回空串。"""
    if not content:
        return ""
    paragraphs = list(re.finditer(r"\S(?:.*?\S)?(?=[^\S\n]*\n[^\S\n]*\n|\s*$)", content, re.S))
    for match in paragraphs:
        paragraph = match.group().strip()
        # PDF 页眉或标题可能与正文处于同一段；仅剥离明确的标题行。
        paragraph = re.sub(
            r"^(?:(?:\d+(?:\.\d+)*\s+)?(?:abstract|introduction|conclusion|"
            r"references|摘要|结论)|\d+(?:\.\d+)*\s+[A-Za-z][^\n.!?]{0,70})\s*\n",
            "", paragraph, flags=re.I,
        ).lstrip()
        if not _is_prose(paragraph):
            continue
        # overlap 可能从英文单词或半句中间开始；跳过该段首个句子。
        start = 0
        ends = _sentence_ends(paragraph)
        if (paragraph[0].isascii() and paragraph[0].islower()) or paragraph[0] in "-–—":
            if not ends:
                continue
            start = ends[0]
            while start < len(paragraph) and paragraph[start].isspace():
                start += 1
        end = 0
        for boundary in ends:
            if start < boundary <= start + _SNIPPET_LIMIT:
                end = boundary
        candidate = paragraph[start:end].strip() if end else ""
        if candidate and _is_prose(candidate):
            return candidate
    return ""


def _build_citations(chunks, max_citations):
    citations = []
    citation_chunks = sorted(
        chunks,
        key=lambda chunk: (
            chunk.get("_citation_priority", 0),
            chunk.get("similarity", 0.0),
        ),
        reverse=True,
    )
    if max_citations <= 0:
        return citations
    for chunk in citation_chunks:
        snippet = _citation_snippet(chunk["content"])
        if not snippet:
            continue
        citations.append({
            "page": chunk["page"],
            "snippet": snippet,
            "chunkId": chunk["chunk_id"],
            # #40：返回切片时写入的归一化 bbox 与精度模式；旧数据可为 null
            "bboxX0": chunk.get("bbox_x0"),
            "bboxY0": chunk.get("bbox_y0"),
            "bboxX1": chunk.get("bbox_x1"),
            "bboxY1": chunk.get("bbox_y1"),
            "bboxMode": chunk.get("bbox_mode"),
            # 契约 1.3.0：引用所在 chunk 的页内阅读顺序，老数据可为 null
            "readingOrder": chunk.get("reading_order"),
        })
        if chunk.get("spans"):
            citations[-1]["spans"] = chunk["spans"]
        if len(citations) >= max_citations:
            break
    return citations

def _token_usage(usage):
    prompt = int(usage.get("prompt_tokens") or 0)
    completion = int(usage.get("completion_tokens") or 0)
    total = int(usage.get("total_tokens") or (prompt + completion))
    cost = (prompt * 0.001 + completion * 0.002) / 1000
    return {
        "prompt": prompt,
        "completion": completion,
        "total": total,
        "costCny": round(cost, 6),
    }

def _result(answer, citations, start, usage=None, model=None):
    if usage is None:
        usage = {}
    return {
        "answer": answer,
        "citations": citations,
        "elapsedMs": int((time.time() - start) * 1000),
        "model": llm_client.model_name(model),
        "tokenUsage": _token_usage(usage),
    }

def answer_question(paper_id, question, top_k=3, max_citations=3,
                    api_key=None, base_url=None, model=None):
    """完整问答链路。调用前由路由层确认论文存在且已有 chunks。

    概览类问题（#84）会放宽到 OVERVIEW_TOP_K，并固定纳入首段/摘要/末段；
    普通问题仍走原来的 top_k + 相似度阈值。
    api_key / base_url / model 由前端设置页按次传入；为空时回退到 .env。
    """
    start = time.time()

    overview = is_overview_question(question)
    term_input = is_term_input(question)
    if overview:
        chunks = search_overview_chunks(paper_id, question, OVERVIEW_TOP_K)
    else:
        chunks = search_chunks(paper_id, question, top_k)

    if len(chunks) == 0:
        return _result(NO_ANSWER, [], start, model=model)

    if not overview:
        # 仅作兜底下限：bge-m3 的相似度整体偏高（同论文内常见 0.5 左右），
        # “是否真的涉及”主要靠 Prompt 约束，不能只依赖这个阈值。
        # 概览题不套这个门：它问的是论文本身，片段里通常有摘要/首末段。
        min_similarity = float(os.getenv("QA_MIN_SIMILARITY", "0.35"))
        if chunks[0]["similarity"] < min_similarity:
            return _result(NO_ANSWER, [], start, model=model)

    remaining = MAX_TOTAL_SECONDS - (time.time() - start)
    if remaining <= 1:
        # 错误码受 frozen 契约约束仍用 LLM_TIMEOUT，但文案要说明慢在检索
        raise QaError("LLM_TIMEOUT", "检索阶段耗时超过预算")

    messages = build_prompt(question, chunks, overview=overview, term_input=term_input)
    try:
        answer, usage = llm_client.chat(
            messages,
            timeout=min(remaining, llm_client.DEFAULT_TIMEOUT),
            api_key=api_key,
            base_url=base_url,
            model=model,
        )
    except llm_client.LLMTimeout:
        raise QaError("LLM_TIMEOUT", "大模型请求超时")
    except llm_client.LLMAuthError as e:
        raise QaError("LLM_AUTH_ERROR", "大模型鉴权失败: " + str(e))
    except Exception as e:
        raise QaError("LLM_ERROR", "大模型调用失败: " + str(e))

    answer = answer.strip()
    if NO_ANSWER in answer:
        citations = []
    else:
        citations = _build_citations(chunks, max_citations)

    return _result(answer, citations, start, usage, model=model)
