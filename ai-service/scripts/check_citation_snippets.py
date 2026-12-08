"""#86 本地三篇论文引用片段抽样检查（不调用模型或服务）。"""

from pathlib import Path

from app.services.chunker import build_chunks
from app.services.pdf_extractor import extract_blocks
from app.services.RAG import _build_citations

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = (
    ("Adaptive-RAG", "data/baseline/adaptive-rag/adaptive-rag.pdf", 4),
    ("Query Rewriting", "data/baseline/query-rewriting/query-rewriting.pdf", 3),
    ("RT-DETR", "data/baseline/rt-detr/rt-detr.pdf", 3),
)


def main():
    total = 0
    for name, path, limit in SAMPLES:
        pdf = ROOT / path
        if not pdf.is_file():
            raise FileNotFoundError(pdf)
        chunks = build_chunks(extract_blocks(str(pdf))[0])
        candidates = []
        for chunk in chunks:
            # 本地尚未入库；使用切片序号模拟 ID，仅验证真实引用构造逻辑。
            item = {**chunk, "chunk_id": chunk["chunk_index"]}
            citations = _build_citations([item], 1)
            if citations:
                candidates.append((chunk, citations[0]["snippet"]))
        valid = candidates
        print(f"\n{name}: {len(valid)}/{len(chunks)} 个 chunk 有合适引用片段")
        if len(valid) < limit:
            raise AssertionError(f"{name} 的有效片段不足 {limit} 条")
        for chunk, snippet in valid[:limit]:
            assert snippet in chunk["content"]
            assert len(snippet) <= 200
            assert snippet[-1] in ".。!?！？"
            total += 1
            print(f"[{total:02}] page={chunk['page']} chunk={chunk['chunk_index']} "
                  f"length={len(snippet)}\n{snippet}\n")
    print(f"自动检查 {total} 条通过；仍需人工复核完整句子与碎片过滤。")


if __name__ == "__main__":
    main()
