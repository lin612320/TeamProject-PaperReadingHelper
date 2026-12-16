"""Run real chunker and repeated save_chunks against a disposable PostgreSQL database."""
import hashlib
import json
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

import psycopg


def main(pdf_path, dsn, output_path):
    from app.db import chunks as store
    from app.services.chunker import build_chunks
    from app.services.pdf_extractor import extract_blocks

    store.get_connection = lambda: psycopg.connect(dsn)
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("create extension if not exists vector")
            cur.execute("create table papers(id bigint primary key)")
            cur.execute("create table chunks(id bigserial primary key, paper_id bigint references papers(id), chunk_index integer not null, page integer not null, content text not null, char_count integer not null, bbox_x0 double precision, bbox_y0 double precision, bbox_x1 double precision, bbox_y1 double precision, bbox_mode text, reading_order integer, embedding vector(1024), unique(paper_id,chunk_index))")
            cur.execute("create table chunk_block(id bigserial primary key, chunk_id bigint not null references chunks(id) on delete cascade, block_index integer not null, page integer not null, reading_order integer, bbox_x0 double precision, bbox_y0 double precision, bbox_x1 double precision, bbox_y1 double precision, bbox_mode text, unique(chunk_id,block_index))")
            cur.execute("insert into papers(id) values(59)")

    print("schema ready", flush=True)
    source_blocks, page_count = extract_blocks(pdf_path)
    print("extracted", page_count, len(source_blocks), flush=True)
    chunks = build_chunks(source_blocks, include_blocks=True)
    print("chunked", len(chunks), flush=True)
    vectors = [[0.0] * 1024 for _ in chunks]

    def snapshot():
        with psycopg.connect(dsn) as conn:
            chunk = conn.execute("select count(*),md5(string_agg(row_to_json(t)::text,'|' order by chunk_index)) from (select chunk_index,page,content,char_count,bbox_x0,bbox_y0,bbox_x1,bbox_y1,bbox_mode,reading_order from chunks where paper_id=59) t").fetchone()
            block = conn.execute("select count(*),md5(string_agg(row_to_json(t)::text,'|' order by chunk_index,block_index)) from (select c.chunk_index,b.block_index,b.page,b.reading_order,b.bbox_x0,b.bbox_y0,b.bbox_x1,b.bbox_y1,b.bbox_mode from chunks c join chunk_block b on b.chunk_id=c.id where c.paper_id=59) t").fetchone()
            page_counts = conn.execute("select b.page,count(distinct (b.reading_order,b.bbox_x0,b.bbox_y0,b.bbox_x1,b.bbox_y1)) from chunks c join chunk_block b on b.chunk_id=c.id where c.paper_id=59 and b.page in (7,10,11) group by b.page order by b.page").fetchall()
            cross = conn.execute("select c.chunk_index,c.content,array_agg(b.page order by b.block_index),array_agg(b.bbox_x0 order by b.block_index),array_agg(b.bbox_x1 order by b.block_index) from chunks c join chunk_block b on b.chunk_id=c.id where c.paper_id=59 group by c.id,c.chunk_index,c.content having count(distinct b.page)=2 order by c.chunk_index").fetchall()
            orphans = conn.execute("select count(*) from chunk_block b left join chunks c on c.id=b.chunk_id where c.id is null").fetchone()[0]
        return {"chunks": chunk[0], "chunkFingerprint": chunk[1], "blockReferences": block[0], "blockFingerprint": block[1], "pageBlockCounts": {str(p): n for p, n in page_counts}, "crossPageChunks": [{"chunkIndex": c[0], "snippet": c[1][-120:], "pages": c[2], "bboxX0": c[3], "bboxX1": c[4]} for c in cross], "orphans": orphans}

    print("saving first parse", flush=True)
    store.save_chunks(59, chunks, vectors)
    print("first save complete", flush=True)
    before = snapshot()
    print("first snapshot complete", flush=True)
    store.save_chunks(59, chunks, vectors)
    print("second save complete", flush=True)
    after = snapshot()
    if before != after or after["orphans"] or after["chunks"] != len(chunks):
        raise AssertionError("Repeated parse changed stored chunk/block data")
    if len(after["crossPageChunks"]) != 1 or after["crossPageChunks"][0]["pages"] != [2, 3]:
        raise AssertionError("Expected one two-page ResNet cross-column bridge")
    result = {"paperId": 59, "pageCount": page_count, "sourceBlocks": len(source_blocks), "chunkCount": len(chunks), "before": before, "after": after, "stable": before == after}
    with open(output_path, "x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
