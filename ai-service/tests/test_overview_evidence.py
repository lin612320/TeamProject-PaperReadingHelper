"""#162 概览题的分段取证与汇总。"""
import json
import unittest
from unittest.mock import patch

from app.services.RAG import (NO_ANSWER, QaError, answer_question,
                              is_overview_question, search_overview_chunks)


def chunk(number, content):
    return {"chunk_id": number, "page": number, "content": content,
            "similarity": 0.8, "reading_order": number}


class OverviewEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.chunks = [
            chunk(10, "The paper introduces a new method for classification."),
            chunk(20, "Experiments show that the method improves accuracy."),
        ]
        self.evidence = json.dumps([
            {"segment": 1, "quote": self.chunks[0]["content"]},
            {"segment": 2, "quote": self.chunks[1]["content"]},
        ])

    def test_anchor_merging_reserves_dense_hits_and_updates_duplicates(self):
        def hit(i, score=0.0):
            return chunk(i, "A complete sentence with enough text.") | {"similarity": score}
        first = [hit(1), hit(2)]
        abstract = [hit(3), hit(4)]
        last = [hit(5), hit(6)]
        conclusion = [hit(7), hit(8)]
        dense = [hit(9, .9), hit(10, .8), hit(1, .7)]
        with patch("app.services.RAG.search_chunks", return_value=dense), \
             patch("app.services.RAG._fetch_anchor_chunks", return_value=(first, abstract, last)), \
             patch("app.services.RAG._fetch_conclusion_chunks", return_value=conclusion):
            found = search_overview_chunks(1, "论文的结论是什么？")
        self.assertEqual(len(found), 8)
        by_id = {item["chunk_id"]: item for item in found}
        self.assertIn(5, by_id)
        self.assertIn(7, by_id)
        self.assertIn(9, by_id)
        self.assertIn(10, by_id)
        self.assertEqual(by_id[1]["similarity"], .7)
        self.assertEqual(by_id[1]["_citation_priority"], 1)

    def test_two_stages_use_only_verified_evidence_and_add_usage(self):
        responses = [(self.evidence, {"prompt_tokens": 10, "completion_tokens": 2}),
                     ("论文提出分类方法，实验显示准确率提高。", {"prompt_tokens": 5, "completion_tokens": 3})]
        with patch("app.services.RAG.search_overview_chunks", return_value=self.chunks), \
             patch("app.services.RAG.llm_client.chat", side_effect=responses) as chat:
            result = answer_question(1, "这篇文献讲了什么？")
        self.assertEqual(chat.call_count, 2)
        self.assertIn("逐段寻找", chat.call_args_list[0].args[0][0]["content"])
        self.assertIn(self.chunks[1]["content"], chat.call_args_list[1].args[0][1]["content"])
        self.assertEqual({c["chunkId"] for c in result["citations"]}, {10, 20})
        self.assertEqual(result["tokenUsage"]["total"], 20)

    def test_synthesis_only_uses_evidence_that_will_be_returned(self):
        evidence = json.dumps([
            {"segment": 2, "quote": self.chunks[1]["content"]},
            {"segment": 1, "quote": self.chunks[0]["content"]},
        ])
        with patch("app.services.RAG.search_overview_chunks", return_value=self.chunks), \
             patch("app.services.RAG.llm_client.chat", side_effect=[(evidence, {}), ("实验显示准确率提高。", {})]) as chat:
            result = answer_question(1, "这篇文献讲了什么？", max_citations=1)
        prompt = chat.call_args_list[1].args[0][1]["content"]
        self.assertIn(self.chunks[1]["content"], prompt)
        self.assertNotIn(self.chunks[0]["content"], prompt)
        self.assertEqual([c["chunkId"] for c in result["citations"]], [20])

    def test_general_overview_prioritizes_method_and_results(self):
        sources = [chunk(1, "Existing methods have limitations."),
                   chunk(2, "We propose a new model for classification."),
                   chunk(3, "Experimental results show improved accuracy.")]
        evidence = json.dumps([{"segment": i, "quote": c["content"]}
                               for i, c in enumerate(sources, 1)])
        with patch("app.services.RAG.search_overview_chunks", return_value=sources), \
             patch("app.services.RAG.llm_client.chat", side_effect=[(evidence, {}), ("提出模型并提高准确率。", {})]):
            result = answer_question(1, "这篇文献讲了什么？", max_citations=2)
        self.assertEqual([c["chunkId"] for c in result["citations"]], [2, 3])

    def test_no_evidence_refuses_without_citations(self):
        with patch("app.services.RAG.search_overview_chunks", return_value=self.chunks), \
             patch("app.services.RAG.llm_client.chat", return_value=("[]", {})) as chat:
            result = answer_question(1, "这篇论文对红烧肉有什么结论？")
        self.assertEqual((result["answer"], result["citations"]), (NO_ANSWER, []))
        self.assertEqual(chat.call_count, 1)

    def test_fabricated_quote_is_error_not_refusal_or_citation(self):
        bad = json.dumps([{"segment": 1, "quote": "A fabricated finding."}])
        with patch("app.services.RAG.search_overview_chunks", return_value=self.chunks), \
             patch("app.services.RAG.llm_client.chat", return_value=(bad, {})):
            with self.assertRaises(QaError) as caught:
                answer_question(1, "这篇文献讲了什么？")
        self.assertEqual(caught.exception.code, "LLM_ERROR")

    def test_whitespace_is_restored_and_invalid_quotes_are_skipped(self):
        first = chunk(10, "The paper introduces\na new method for classification. Another sentence gives the results.")
        evidence = json.dumps([
            {"segment": 1, "quote": "The paper introduces a new method for classification."},
            {"segment": 1, "quote": "Another sentence gives the results."},
            {"segment": 1, "quote": "A fabricated claim."},
        ])
        with patch("app.services.RAG.search_overview_chunks", return_value=[first]), \
             patch("app.services.RAG.llm_client.chat", side_effect=[(evidence, {}), ("有依据的总结。", {})]) as chat:
            result = answer_question(1, "这篇文献讲了什么？")
        user_prompt = chat.call_args_list[1].args[0][1]["content"]
        self.assertIn("introduces\na new method", user_prompt)
        self.assertIn("Another sentence gives the results.", user_prompt)
        self.assertNotIn("fabricated", user_prompt)
        self.assertEqual(len(result["citations"]), 2)
        self.assertTrue(any("Another sentence" in citation["snippet"] for citation in result["citations"]))

    def test_line_break_hyphenation_matches_without_inventing_text(self):
        source = "This selec-\ntion uses a classi-\nfier to predict complexity."
        evidence = json.dumps([{"segment": 1, "quote": "This selection uses a classifier to predict complexity."}])
        with patch("app.services.RAG.search_overview_chunks", return_value=[chunk(10, source)]), \
             patch("app.services.RAG.llm_client.chat", side_effect=[(evidence, {}), ("使用分类器。", {})]) as chat:
            result = answer_question(1, "这篇文献讲了什么？")
        self.assertIn(source, chat.call_args_list[1].args[0][1]["content"])
        self.assertEqual(result["citations"][0]["snippet"], source)

    def test_preserved_hyphen_matches_pdf_line_break(self):
        source = "We propose a frequency-\ndomain model for improved identification."
        evidence = json.dumps([{"segment": 1, "quote": source.replace("-\n", "-")}])
        with patch("app.services.RAG.search_overview_chunks", return_value=[chunk(10, source)]), \
             patch("app.services.RAG.llm_client.chat", side_effect=[(evidence, {}), ("提出频域模型。", {})]):
            result = answer_question(1, "这篇文献讲了什么？")
        self.assertEqual(result["citations"][0]["snippet"], source)

    def test_long_source_sentence_uses_displayed_snippet_for_synthesis(self):
        text = "The method " + ("uses additional contextual information " * 9) + "to improve prediction."
        evidence = json.dumps([{"segment": 1, "quote": text}])
        with patch("app.services.RAG.search_overview_chunks", return_value=[chunk(10, text)]), \
             patch("app.services.RAG.llm_client.chat", side_effect=[(evidence, {}), ("方法使用上下文。", {})]) as chat:
            result = answer_question(1, "这篇文献讲了什么？")
        snippet = result["citations"][0]["snippet"]
        self.assertIn(snippet, chat.call_args_list[1].args[0][1]["content"])
        self.assertNotIn(text, chat.call_args_list[1].args[0][1]["content"])
        self.assertLessEqual(len(snippet), 200)
        self.assertTrue(snippet.endswith("."))
        self.assertIn(snippet, text)

    def test_invalid_evidence_is_not_mistaken_for_no_answer(self):
        with patch("app.services.RAG.search_overview_chunks", return_value=self.chunks), \
             patch("app.services.RAG.llm_client.chat", return_value=("not json", {})):
            with self.assertRaises(QaError) as caught:
                answer_question(1, "这篇文献讲了什么？")
        self.assertEqual(caught.exception.code, "LLM_ERROR")

    def test_synthesis_uses_remaining_time_budget(self):
        with patch("app.services.RAG.search_overview_chunks", return_value=self.chunks), \
             patch("app.services.RAG.time.time", side_effect=[100, 100, 101, 124]), \
             patch("app.services.RAG.llm_client.chat", return_value=(self.evidence, {})) as chat:
            with self.assertRaises(QaError) as caught:
                answer_question(1, "这篇文献讲了什么？")
        self.assertEqual(caught.exception.code, "LLM_TIMEOUT")
        self.assertEqual(chat.call_count, 1)

    def test_synthesis_refusal_has_no_citation(self):
        with patch("app.services.RAG.search_overview_chunks", return_value=self.chunks), \
             patch("app.services.RAG.llm_client.chat", side_effect=[(self.evidence, {}), (NO_ANSWER, {})]):
            result = answer_question(1, "这篇文献讲了什么？")
        self.assertEqual(result["citations"], [])

    def test_citation_limit_and_method_comparison(self):
        self.assertTrue(is_overview_question("比较方法有哪些差异？"))
        with patch("app.services.RAG.search_overview_chunks", return_value=self.chunks), \
             patch("app.services.RAG.llm_client.chat", side_effect=[(self.evidence, {}), ("有依据的部分。", {})]):
            result = answer_question(1, "这篇文献讲了什么？", max_citations=0)
        self.assertEqual(result["citations"], [])


if __name__ == "__main__":
    unittest.main()
