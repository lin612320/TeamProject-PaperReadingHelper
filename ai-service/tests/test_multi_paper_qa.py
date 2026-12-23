"""#177 多论文证据、来源和单篇兼容回归。"""
import json
import unittest
from unittest.mock import MagicMock, patch

from app.routers.qa import AskRequest, ask
from app.services.RAG import NO_ANSWER, QaError, answer_multi_question


def chunk(number, text):
    return {"chunk_id": number, "page": number, "content": text,
            "similarity": 0.8, "reading_order": 0}


class MultiPaperTests(unittest.TestCase):
    def setUp(self):
        self.papers = [(1, "Paper A"), (2, "Paper B")]
        self.a = chunk(10, "The first paper proposes a new method.")
        self.b = chunk(20, "The second paper evaluates another method.")
        self.evidence = json.dumps([
            {"segment": 1, "quote": self.a["content"]},
            {"segment": 2, "quote": self.b["content"]},
        ])

    def test_retrieval_query_is_scoped_to_each_title_and_preserves_question(self):
        with patch("app.services.RAG.search_chunks", side_effect=[[self.a], [self.b]]) as search, \
             patch("app.services.RAG.llm_client.chat", side_effect=[(self.evidence, {}), ("两篇方法不同。", {})]):
            answer_multi_question(self.papers, "分别比较两篇论文的核心方法和区别。", top_k=7)
        first_query = search.call_args_list[0].args[1]
        second_query = search.call_args_list[1].args[1]
        self.assertIn("Paper A", first_query)
        self.assertIn("Paper B", second_query)
        self.assertIn("分别比较两篇论文的核心方法和区别", first_query)
        self.assertIn("核心方法", first_query)
        self.assertEqual([call.args[2] for call in search.call_args_list], [24, 24])

    def test_method_comparison_promotes_method_passages_before_the_two_chunk_quota(self):
        title = chunk(30, "Title and author information only.") | {"similarity": 0.95}
        method_a = chunk(31, "The first paper proposes a new multimodal method.") | {"similarity": 0.60}
        method_a2 = chunk(32, "This paper introduces an encoder-decoder architecture.") | {"similarity": 0.50}
        other = chunk(33, "Background discussion without a proposed method.") | {"similarity": 0.45}
        method_b = chunk(40, "The second paper proposes a distinct detection method.")
        evidence = json.dumps([
            {"segment": 1, "quote": method_a["content"]},
            {"segment": 2, "quote": method_a2["content"]},
            {"segment": 3, "quote": method_b["content"]},
        ])
        with patch("app.services.RAG.search_chunks", side_effect=[
                [title, other, method_a, method_a2], [method_b]]) as search, \
             patch("app.services.RAG.llm_client.chat", side_effect=[(evidence, {}), ("两篇均提出了不同方法。", {})]) as chat:
            answer_multi_question(self.papers, "分别比较两篇论文的核心方法和区别。")
        self.assertEqual([call.args[2] for call in search.call_args_list], [24, 24])
        evidence_prompt = chat.call_args_list[0].args[0][1]["content"]
        self.assertNotIn(title["content"], evidence_prompt)
        self.assertIn(method_a["content"], evidence_prompt)
        self.assertIn(method_a2["content"], evidence_prompt)

    def test_regular_question_query_keeps_original_intent(self):
        from app.services.RAG import _paper_retrieval_question
        query = _paper_retrieval_question("Paper A", "实验用了什么数据集？")
        self.assertIn("Paper A", query)
        self.assertIn("实验用了什么数据集？", query)
        self.assertNotIn("核心方法", query)

    def test_sources_and_quota(self):
        with patch("app.services.RAG.search_chunks", side_effect=[[self.a], [self.b]]) as search, \
             patch("app.services.RAG.llm_client.chat", side_effect=[(self.evidence, {}), ("两篇方法不同。", {})]) as chat:
            result = answer_multi_question(self.papers, "比较方法", top_k=8, max_citations=3)
        self.assertEqual([call.args[2] for call in search.call_args_list], [24, 24])
        self.assertEqual([(c["paperId"], c["paperTitle"]) for c in result["citations"]], self.papers)
        self.assertIn("Paper A", chat.call_args_list[1].args[0][1]["content"])
        self.assertIn("Paper B", chat.call_args_list[1].args[0][1]["content"])

    def test_two_per_paper_and_balanced_citation_limit(self):
        a2 = chunk(11, "The first paper also describes additional results.")
        b2 = chunk(21, "The second paper also reports experimental results.")
        candidates = [self.a, a2, self.b, b2]
        evidence = json.dumps([{"segment": i, "quote": c["content"]}
                               for i, c in enumerate(candidates, 1)])
        with patch("app.services.RAG.search_chunks", side_effect=[[self.a, a2], [self.b, b2]]), \
             patch("app.services.RAG.llm_client.chat", side_effect=[(evidence, {}), ("比较结果。", {})]) as chat:
            result = answer_multi_question(self.papers, "比较", top_k=8, max_citations=3)
        self.assertEqual([c["paperId"] for c in result["citations"]], [1, 2, 1])
        prompt = chat.call_args_list[1].args[0][1]["content"]
        self.assertNotIn(b2["content"], prompt)

    def test_partial_answer_keeps_citation_even_with_refusal_phrase(self):
        evidence = json.dumps([{"segment": 1, "quote": self.a["content"]}])
        with patch("app.services.RAG.search_chunks", side_effect=[[self.a], [self.b]]), \
             patch("app.services.RAG.llm_client.chat", side_effect=[(evidence, {}), ("第一篇提出新方法；第二篇本文未涉及该内容。", {})]):
            result = answer_multi_question(self.papers, "比较", max_citations=3)
        self.assertEqual([c["paperId"] for c in result["citations"]], [1])

    def test_no_evidence_refuses(self):
        with patch("app.services.RAG.search_chunks", side_effect=[[self.a], [self.b]]), \
             patch("app.services.RAG.llm_client.chat", return_value=("[]", {})) as chat:
            result = answer_multi_question(self.papers, "无关问题")
        self.assertEqual((result["answer"], result["citations"]), (NO_ANSWER, []))
        self.assertEqual(chat.call_count, 1)

    def test_string_segment_numbers_are_accepted_with_verified_quote(self):
        for segment in ("片段1", "1", " 片段 1 "):
            with self.subTest(segment=segment):
                evidence = json.dumps([{"segment": segment, "quote": self.a["content"]}])
                with patch("app.services.RAG.search_chunks", side_effect=[[self.a], [self.b]]), \
                     patch("app.services.RAG.llm_client.chat", side_effect=[(evidence, {}), ("第一篇提出新方法。", {})]):
                    result = answer_multi_question(self.papers, "比较")
                self.assertEqual([c["paperId"] for c in result["citations"]], [1])

    def test_string_segment_does_not_allow_fabricated_quote(self):
        evidence = json.dumps([{"segment": "片段1", "quote": "A fabricated claim."}])
        with patch("app.services.RAG.search_chunks", side_effect=[[self.a], [self.b]]), \
             patch("app.services.RAG.llm_client.chat", return_value=(evidence, {})):
            with self.assertRaises(QaError):
                answer_multi_question(self.papers, "比较")

    def test_fabricated_evidence_is_error(self):
        with patch("app.services.RAG.search_chunks", side_effect=[[self.a], [self.b]]), \
             patch("app.services.RAG.llm_client.chat", return_value=('[{"segment":1,"quote":"Invented evidence."}]', {})):
            with self.assertRaises(QaError):
                answer_multi_question(self.papers, "比较")

    def test_citation_limit_also_limits_synthesis(self):
        with patch("app.services.RAG.search_chunks", side_effect=[[self.a], [self.b]]), \
             patch("app.services.RAG.llm_client.chat", side_effect=[(self.evidence, {}), ("第一篇提出方法。", {})]) as chat:
            result = answer_multi_question(self.papers, "比较", max_citations=1)
        prompt = chat.call_args_list[1].args[0][1]["content"]
        self.assertNotIn(self.b["content"], prompt)
        self.assertEqual(len(result["citations"]), 1)

    def test_zero_citations_still_answers_without_citations(self):
        with patch("app.services.RAG.search_chunks", side_effect=[[self.a], [self.b]]), \
             patch("app.services.RAG.llm_client.chat", side_effect=[(self.evidence, {}), ("两篇方法不同。", {})]):
            result = answer_multi_question(self.papers, "比较", max_citations=0)
        self.assertEqual(result["citations"], [])
        self.assertEqual(result["answer"], "两篇方法不同。")


class RouterTests(unittest.TestCase):
    def cursor(self, rows):
        conn = MagicMock()
        cur = conn.__enter__.return_value.cursor.return_value.__enter__.return_value
        cur.fetchone.side_effect = rows
        return conn, cur

    def test_multi_takes_precedence_and_checks_all(self):
        conn, cur = self.cursor([("A",), (1,), ("B",), (1,)])
        with patch("app.routers.qa.get_connection", return_value=conn), \
             patch("app.routers.qa.answer_multi_question", return_value={"answer": "ok"}) as multi, \
             patch("app.routers.qa.answer_question") as single:
            result = ask(AskRequest(paperId=999, paperIds=[1, 2], question="比较"))
        self.assertEqual(result, {"answer": "ok"})
        self.assertEqual(multi.call_args.args[0], [(1, "A"), (2, "B")])
        self.assertEqual(cur.execute.call_count, 4)
        single.assert_not_called()

    def test_missing_second_paper_does_not_answer_partially(self):
        conn, _ = self.cursor([("A",), (1,), None])
        with patch("app.routers.qa.get_connection", return_value=conn), \
             patch("app.routers.qa.answer_multi_question") as multi:
            response = ask(AskRequest(paperIds=[1, 2], question="比较"))
        self.assertEqual(response.status_code, 404)
        multi.assert_not_called()

    def test_single_path_unchanged(self):
        conn, _ = self.cursor([(1,), (1,)])
        with patch("app.routers.qa.get_connection", return_value=conn), \
             patch("app.routers.qa.answer_question", return_value={"answer": "ok"}) as single:
            self.assertEqual(ask(AskRequest(paperId=7, question="问题")), {"answer": "ok"})
        self.assertEqual(single.call_args.args[0], 7)

    def test_duplicate_paper_ids_are_deduplicated(self):
        conn, cur = self.cursor([("A",), (1,)])
        with patch("app.routers.qa.get_connection", return_value=conn), \
             patch("app.routers.qa.answer_multi_question", return_value={}) as multi:
            ask(AskRequest(paperIds=[1, 1], question="问题"))
        self.assertEqual(multi.call_args.args[0], [(1, "A")])
        self.assertEqual(cur.execute.call_count, 2)

    def test_invalid_list_rejected(self):
        for ids in ([], [1, 2, 3, 4, 5, 6], [0]):
            with self.subTest(ids=ids):
                self.assertEqual(ask(AskRequest(paperIds=ids, question="问题")).status_code, 422)


if __name__ == "__main__":
    unittest.main()
