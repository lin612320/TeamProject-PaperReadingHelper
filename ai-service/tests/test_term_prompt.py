"""#109 短术语输入采用定义式提示且保留原有拒答边界。"""
import unittest
from unittest.mock import patch

from app.services.RAG import (
    NO_ANSWER,
    answer_question,
    build_prompt,
    is_term_input,
)


def chunk(content, chunk_id=1, similarity=0.8):
    return {
        "content": content,
        "chunk_id": chunk_id,
        "page": 2,
        "similarity": similarity,
        "bbox_x0": 0.1,
        "bbox_y0": 0.2,
        "bbox_x1": 0.4,
        "bbox_y1": 0.5,
        "bbox_mode": "block",
        "reading_order": 1,
    }


class TermPromptTests(unittest.TestCase):
    def test_bare_term_uses_definition_prompt(self):
        self.assertTrue(is_term_input("attention"))
        self.assertTrue(is_term_input("MSCA 模块"))
        prompt = build_prompt("attention", [chunk("Attention recalibrates channel features.")], term_input=True)
        self.assertIn("定义式回答", prompt[0]["content"])
        self.assertIn("不要因为问题简短或没有问号就直接拒答", prompt[0]["content"])
        self.assertIn("本文未涉及该内容", prompt[0]["content"])

    def test_explanatory_term_request_uses_definition_prompt(self):
        self.assertTrue(is_term_input("解释一下文中出现的hue"))
        self.assertTrue(is_term_input("解释一下文中出现的hue的msca模块的公式"))

    def test_explicit_question_keeps_regular_prompt(self):
        self.assertFalse(is_term_input("attention是什么？"))
        self.assertFalse(is_term_input("红烧肉怎么做"))
        prompt = build_prompt("attention是什么？", [chunk("Attention recalibrates channel features.")])
        self.assertNotIn("定义式回答", prompt[0]["content"])
        self.assertIn("如果只是字面相关、但没有给出答案", prompt[0]["content"])

    def test_regular_prompt_allows_supported_partial_answers(self):
        prompt = build_prompt("分别是什么，颜色代码是多少？", [chunk("The method has two categories.")])
        system = prompt[0]["content"]
        self.assertIn("认真区分肯定和否定", system)
        self.assertIn("先回答有依据的部分", system)
        self.assertIn("部分回答时不要使用“本文未涉及该内容”", system)
        self.assertIn("所有问题部分均无依据", system)

    def test_partial_answer_keeps_citation(self):
        evidence = chunk("Green infrastructure was considered part of the HUE category.")
        answer = "绿色基础设施属于 HUE；颜色代码无法从当前片段确认。"
        with patch("app.services.RAG.search_chunks", return_value=[evidence]), \
             patch("app.services.RAG.llm_client.chat", return_value=(answer, {})):
            result = answer_question(1, "绿色基础设施如何分类，颜色代码是多少？")
        self.assertEqual(result["answer"], answer)
        self.assertEqual(len(result["citations"]), 1)

    def test_term_answer_keeps_citation(self):
        evidence = chunk("Attention recalibrates channel features.")
        with patch("app.services.RAG.search_chunks", return_value=[evidence]), \
             patch("app.services.RAG.llm_client.chat", return_value=("本文中的 attention 用于重标定通道特征。", {})) as chat:
            result = answer_question(1, "attention")
        self.assertEqual(len(result["citations"]), 1)
        self.assertIn("定义式回答", chat.call_args.args[0][0]["content"])

    def test_unrelated_term_can_still_be_refused_without_citation(self):
        evidence = chunk("The paper proposes an attention module.")
        with patch("app.services.RAG.search_chunks", return_value=[evidence]), \
             patch("app.services.RAG.llm_client.chat", return_value=(NO_ANSWER, {})):
            result = answer_question(1, "红烧肉做法")
        self.assertEqual(result["answer"], NO_ANSWER)
        self.assertEqual(result["citations"], [])


if __name__ == "__main__":
    unittest.main()
