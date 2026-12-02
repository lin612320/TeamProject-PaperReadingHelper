"""#86 引用截断、碎片过滤与引用元数据回归。"""

import unittest
from unittest.mock import patch

from app.services.RAG import _build_citations, _citation_snippet, answer_question


def chunk(content, chunk_id=1, similarity=0.8, priority=0):
    return {"content": content, "chunk_id": chunk_id, "page": 3,
            "similarity": similarity, "_citation_priority": priority,
            "bbox_x0": 0.1, "bbox_y0": 0.2, "bbox_x1": 0.4, "bbox_y1": 0.5,
            "bbox_mode": "precise", "reading_order": 2}


class CitationSnippetTests(unittest.TestCase):
    def test_truncate_at_sentence_boundary(self):
        first = "This is an example of a complete sentence."
        text = first + " " + "This long unfinished sentence has many words " * 10
        self.assertEqual(_citation_snippet(text), first)

    def test_chinese_sentences(self):
        self.assertEqual(_citation_snippet("本文提出了一种方法。该方法能够提高准确率！"),
                         "本文提出了一种方法。该方法能够提高准确率！")

    def test_abbreviations_and_decimal_are_not_boundaries(self):
        text = "For example, e.g. the method uses 1.25 units. This is effective."
        self.assertEqual(_citation_snippet(text), text)
        self.assertEqual(_citation_snippet("The authors, e.g. " + "word " * 50), "")

    def test_skip_fragments_before_prose(self):
        text = "Table 1 Results\n\n0.12 0.44 0.55\n\nx = y + 4\n\nThe system improves retrieval accuracy."
        self.assertEqual(_citation_snippet(text), "The system improves retrieval accuracy.")

    def test_skip_overlap_ending_mid_sentence(self):
        text = "trieval system solves the task. The new method improves overall accuracy."
        self.assertEqual(_citation_snippet(text), "The new method improves overall accuracy.")

    def test_spaces_before_paragraph_break_do_not_join_fragments(self):
        text = "Incomplete fragment, \n\nAnother complete sentence is here."
        self.assertEqual(_citation_snippet(text), "Another complete sentence is here.")

    def test_no_suitable_sentence(self):
        self.assertEqual(_citation_snippet("This " + "word " * 50), "")
        self.assertEqual(_citation_snippet("Table 1 Results\n\nx = 1 + 2"), "")
        self.assertEqual(_citation_snippet(""), "")

    def test_unpunctuated_paragraph_is_not_assumed_complete(self):
        text = "This paragraph has no verified ending\n\nTable 1 Results"
        self.assertEqual(_citation_snippet(text), "")

    def test_title_line_and_body_in_same_paragraph(self):
        text = "1 Introduction\nThis paper proposes an effective system."
        self.assertEqual(_citation_snippet(text), "This paper proposes an effective system.")

    def test_skip_bad_chunks_and_keep_ranked_metadata(self):
        candidates = [chunk("Table 1", 1, 0.99),
                      chunk("This sentence has a valid citation.", 2, 0.8),
                      chunk("Another useful sentence is included.", 3, 0.7)]
        citations = _build_citations(candidates, 2)
        self.assertEqual([c["chunkId"] for c in citations], [2, 3])
        self.assertEqual(citations[0]["page"], 3)
        self.assertEqual(citations[0]["bboxX0"], 0.1)
        self.assertEqual(citations[0]["bboxMode"], "precise")
        self.assertEqual(citations[0]["readingOrder"], 2)
        self.assertEqual(_build_citations(candidates, 0), [])

    def test_priority_is_preserved(self):
        candidates = [chunk("This is a good regular result.", 1, 0.95),
                      chunk("This is a good priority result.", 2, 0.4, 2)]
        self.assertEqual(_build_citations(candidates, 1)[0]["chunkId"], 2)

    def test_answer_and_refusal(self):
        chunks = [chunk("This is a meaningful evidence sentence.")]
        with patch("app.services.RAG.search_chunks", return_value=chunks), \
             patch("app.services.RAG.llm_client.chat", return_value=("Answer", {})):
            self.assertEqual(len(answer_question(1, "specific question")["citations"]), 1)
        with patch("app.services.RAG.search_chunks", return_value=chunks), \
             patch("app.services.RAG.llm_client.chat", return_value=("本文未涉及该内容", {})):
            self.assertEqual(answer_question(1, "specific question")["citations"], [])


if __name__ == "__main__":
    unittest.main()
