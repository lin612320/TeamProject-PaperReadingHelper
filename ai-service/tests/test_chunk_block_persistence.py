"""来源块保存的无数据库测试。"""
import copy

import pytest

from app.db import chunks as db
from app.services import ingest


class FakeConnection:
    def __init__(self, migrated=True, fail_blocks=False):
        self.migrated = migrated
        self.fail_blocks = fail_blocks
        self.saved = {"chunks": [], "blocks": []}
        self.calls = []
        self.next_id = 0

    def __enter__(self):
        self.snapshot = copy.deepcopy(self.saved)
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type:
            self.saved = self.snapshot

    def cursor(self):
        return self

    def execute(self, sql, params=None):
        self.calls.append((sql, params))
        if "to_regclass" in sql:
            self.result = ("chunk_block" if self.migrated else None,)
        elif "for update" in sql:
            self.result = (params[0],)
        elif "information_schema" in sql:
            self.result = (1,)
        elif sql.startswith("delete from chunks"):
            self.saved = {"chunks": [], "blocks": []}
        elif sql.startswith("insert into chunks"):
            self.next_id += 1
            self.saved["chunks"].append((self.next_id, params))
            self.result = (self.next_id,)
        else:
            raise AssertionError(sql)

    def fetchone(self):
        return self.result

    def executemany(self, sql, values):
        self.calls.append((sql, values))
        if sql.startswith("insert into chunk_block"):
            if self.fail_blocks:
                raise RuntimeError("simulated insert failure")
            self.saved["blocks"].extend(values)
        elif sql.startswith("insert into chunks"):
            for value in values:
                self.execute(sql, value)
        else:
            raise AssertionError(sql)


def sample():
    return [{"chunk_index": 0, "page": 1, "content": "text", "char_count": 4,
             "blocks": [{"block_index": 0, "page": 1, "reading_order": 2,
                         "bbox_x0": 0.1, "bbox_y0": 0.2, "bbox_x1": 0.8,
                         "bbox_y1": 0.3, "bbox_mode": "block"},
                        {"block_index": 1, "page": 2, "reading_order": None}]}]


def test_saves_blocks_against_returned_chunk_ids_and_replaces_on_reparse(monkeypatch):
    conn = FakeConnection()
    monkeypatch.setattr(db, "get_connection", lambda: conn)
    for _ in range(2):
        assert db.save_chunks(7, sample(), [[0.1, 0.2]]) == 1
        assert len(conn.saved["chunks"]) == 1
        chunk_id = conn.saved["chunks"][0][0]
        assert conn.saved["blocks"] == [
            (chunk_id, 0, 1, 2, 0.1, 0.2, 0.8, 0.3, "block"),
            (chunk_id, 1, 2, None, None, None, None, None, None),
        ]
    assert any("for update" in sql for sql, _ in conn.calls)


def test_multiple_chunks_keep_their_own_blocks(monkeypatch):
    conn = FakeConnection()
    monkeypatch.setattr(db, "get_connection", lambda: conn)
    first = sample()[0]
    second = copy.deepcopy(first)
    second["chunk_index"] = 1
    second["blocks"] = [{"block_index": 0, "page": 3}]
    db.save_chunks(7, [first, second], [[0.1], [0.2]])
    first_id, second_id = [row[0] for row in conn.saved["chunks"]]
    assert [row[0] for row in conn.saved["blocks"]] == [first_id, first_id, second_id]
    assert conn.saved["blocks"][-1][1:4] == (0, 3, None)


def test_mixed_source_availability_is_rejected_before_connecting(monkeypatch):
    def no_connection():
        raise AssertionError("should not connect")
    monkeypatch.setattr(db, "get_connection", no_connection)
    first = sample()[0]
    second = copy.deepcopy(first)
    del second["blocks"]
    with pytest.raises(ValueError, match="blocks"):
        db.save_chunks(7, [first, second], [[0.1], [0.2]])


def test_missing_table_fails_before_delete(monkeypatch):
    conn = FakeConnection(migrated=False)
    conn.saved = {"chunks": ["old"], "blocks": []}
    monkeypatch.setattr(db, "get_connection", lambda: conn)
    with pytest.raises(db.MissingChunkBlockTableError, match="1.4.0"):
        db.save_chunks(7, sample(), [[0.1]])
    assert conn.saved["chunks"] == ["old"]
    assert not any(sql.startswith("delete") for sql, _ in conn.calls)


def test_failed_block_insert_rolls_back_deletion_and_new_chunks(monkeypatch):
    conn = FakeConnection(fail_blocks=True)
    conn.saved = {"chunks": ["old"], "blocks": ["old block"]}
    monkeypatch.setattr(db, "get_connection", lambda: conn)
    with pytest.raises(RuntimeError, match="simulated"):
        db.save_chunks(7, sample(), [[0.1]])
    assert conn.saved == {"chunks": ["old"], "blocks": ["old block"]}


def test_legacy_chunks_still_work_without_block_table(monkeypatch):
    conn = FakeConnection(migrated=False)
    monkeypatch.setattr(db, "get_connection", lambda: conn)
    chunk = sample()[0]
    del chunk["blocks"]
    assert db.save_chunks(7, [chunk], [[0.1]]) == 1
    assert not any("to_regclass" in sql for sql, _ in conn.calls)


def test_ingest_requests_and_saves_source_blocks(monkeypatch):
    monkeypatch.setattr(ingest.os.path, "isfile", lambda _: True)
    monkeypatch.setattr(ingest, "extract_blocks", lambda _: (["input"], 2))
    built = sample()
    def build(blocks, include_blocks=False):
        assert blocks == ["input"] and include_blocks is True
        return built
    monkeypatch.setattr(ingest, "build_chunks", build)
    class Vectors(list):
        shape = (1, 2)
    vectors = Vectors([[0.1, 0.2]])
    monkeypatch.setattr(ingest, "embed_texts", lambda texts: vectors)
    def save(paper_id, chunks, actual_vectors):
        assert (paper_id, chunks, actual_vectors) == (7, built, vectors)
        return 1
    monkeypatch.setattr(ingest, "save_chunks", save)
    assert ingest.ingest_paper(7, "file.pdf")["chunkCount"] == 1


def test_ingest_reports_missing_migration(monkeypatch):
    monkeypatch.setattr(ingest.os.path, "isfile", lambda _: True)
    monkeypatch.setattr(ingest, "extract_blocks", lambda _: ([], 1))
    monkeypatch.setattr(ingest, "build_chunks", lambda *args, **kwargs: sample())
    monkeypatch.setattr(ingest, "embed_texts", lambda _: [[0.1]])
    def fail(*args):
        raise db.MissingChunkBlockTableError("请迁移")
    monkeypatch.setattr(ingest, "save_chunks", fail)
    with pytest.raises(ingest.IngestError) as error:
        ingest.ingest_paper(7, "file.pdf")
    assert error.value.code == "INTERNAL_ERROR"
    assert "迁移" in error.value.message
