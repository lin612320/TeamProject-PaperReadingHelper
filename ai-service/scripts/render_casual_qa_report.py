#!/usr/bin/env python3
"""Render a reviewed, local paired-QA snapshot as a readable Markdown record."""
import argparse
import json
import statistics
from pathlib import Path

NOTES = {
    'T01': '两次均作概览；本次未修改概览分支。',
    'T02': '两次均说明 Transformer 的主要贡献；概览分支未改。',
    'T03': '两次均回答研究问题；概览分支未改，细节有所差异。',
    'T04': '两次均概括自适应选择检索策略；概览分支未改。',
    'T05': '两次均给出核心思路；概览分支未改，细节未逐项验真。',
    'T06': '两次均描述自适应选择和分类器；概览分支未改。',
    'T07': '两次均回答不使用循环网络。',
    'T08': '原方案拒答；新方案说未找到位置机制并补充 self-attention，未回答词序如何编码。',
    'T09': '两次均提及英德任务 28.4 BLEU。',
    'T10': '两次均回答英语成分句法分析。',
    'T11': '原方案拒答；新方案解释并行多头计算，但未说明完整作用，属于部分回答。',
    'T12': '两次均解释 attention 的 query、key、value 映射。',
    'T13': '原方案拒答；新方案基于片段回答也可以不检索。',
    'T14': '两次都回答依据复杂度选择；新方案额外说明细节不确定。',
    'T15': '两次均回答使用 BM25。',
    'T16': '两次均介绍 F1、EM 与 Acc。',
    'T17': '原方案拒答；新方案未提供所问数据集名称，列举片段中的相关背景，不算答出该问题。',
    'T18': '两次都区分简单和复杂问题；新方案称简单问题“不能”同样处理，片段只说会产生不必要的计算开销，是过度推断。',
    'T19': '无依据负控，两次均拒答；只检查提供的片段，不断言全文。',
    'T20': '无依据负控，两次均拒答；只检查提供的片段，不断言全文。',
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.input.read_text(encoding='utf-8').splitlines() if line.strip()]
    pairs = {}
    for row in rows:
        pairs.setdefault(row['id'], {})[row['variant']] = row
    if len(pairs) != 20 or any(set(pair) != {'before', 'after'} for pair in pairs.values()):
        raise ValueError('Expected 20 complete before/after pairs')
    lines = [
        '# 口语化问答对照记录', '',
        '日期：2026-12-13。固定两篇论文的正式数据库，使用正式检索函数和 0.35 阈值；每题先检索一次，改动前后复用同一批片段。普通问题 top-3，概览走现有 top-8 和结构锚点；请求参数为 temperature=0、非流式，模型请求名见下方。每组只调用一次，顺序交替。', '',
        '这不是完整产品端到端测试：未经过前端、后端或正式问答接口，也未运行引用构造；回答与检索候选的对应通过人工抽查，不能当作全文事实及引用质量的全面评估。问题由实验者编写，模拟用户口语，不是实际用户日志。', '',
        '## 汇总', '',
        '- 共 20 题、40 次调用；均成功。6 题概览使用未修改的相同提示词，仅作回归观察；12 题走改动过的普通问答；另 2 题为无依据负控。',
        '- 12 道普通论文问题中，旧提示词 4 次输出固定拒答，新提示词 0 次。这不等于多答对 4 题：T13 找到了明确支持的判断，T11 给出了部分解释；T08、T17 没有回答问题的核心，T18 存在将效率问题说成“不能”的过度推断。单次退化现象不能证明普遍退化；从用户体验看，减少整体拒答并提供部分信息具有价值。总样本量较小，不能代表更大规模测试下的实际表现。',
        '- 人工以“是否给出问题核心信息且没有观察到关键错误”为口径粗看，普通题旧、新均为 8/12；T11 新版另有部分回答。这个统计基于同一组小样本和有限证据检查，不代表整体准确率。',
        '- 6 道概览题两次均未输出固定拒答；两次提示词完全相同，差异属于模型输出波动，不能归因于本次改动。概览细节未逐项验证。2 道无依据负控在两组均拒答；不能由此推断所有无依据问题都会拒答。',
        '- 提示词让模型避免在部分回答中使用固定拒答短句，以免现有代码清空引用；但该约束不能保证每次生效，且已有引用是候选片段而非逐条主张验证。',
        '- 本实验没有测首字：使用现行非流式调用，仅可比较模型请求至完整回答的时间；不含每次独立检索、网络网关和前端。', '',
    ]
    for variant in ('before', 'after'):
        times = [row['answer_seconds'] for row in rows if row['variant'] == variant and row['status'] == 'ok']
        lines.append(f'- {"改动前" if variant == "before" else "改动后"}完整响应时间中位数：{statistics.median(times):.3f} 秒（{len(times)} 次；含网络及缓存波动，不能推断线上稳定时延）。')
    lines += ['', '## 问题与逐次回答', '']
    for case_id, pair in sorted(pairs.items()):
        before, after = pair['before'], pair['after']
        lines += [f"### {case_id}｜{before['question']}", '',
                  f"- 论文：{before['paper']}；实际分支：{before['branch']}；请求模型名：{before['model']}。",
                  '- 片段页码与块编号：' + '、'.join(f"第 {h['page']} 页 / chunk {h['chunk_index']}" for h in before['hits']) + '。',
                  f"- 检查：{NOTES[case_id]}", '',
                  '**改动前：** ' + before.get('answer', '[调用失败]'), '',
                  '**改动后：** ' + after.get('answer', '[调用失败]'), '']
    lines += ['## 文件与复现', '',
              '实验脚本：[casual_qa_comparison.py](scripts/casual_qa_comparison.py)。完整检索片段、分数、token 和逐次耗时保存在本地 snapshots/casual_qa_20261213.jsonl；论文、数据库、模型缓存和 API 配置需自行准备，原始快照未纳入提交。', '']
    args.output.write_text('\n'.join(lines), encoding='utf-8')


if __name__ == '__main__':
    main()
