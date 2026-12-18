"""#162 固定题库：对本机 AI 服务分别留存前测和后测，再比较。

示例（需分别启动对应版本的服务，且六篇论文已经解析）：
  python -m scripts.overview_rc_evaluation run --paper-ids 1 2 3 4 5 6 --label before --out before.json
  python -m scripts.overview_rc_evaluation run --paper-ids 1 2 3 4 5 6 --label after --out after.json
  python -m scripts.overview_rc_evaluation compare --before before.json --after after.json --out comparison.json

只请求本机服务，不负责导入/删除论文。服务本身可能使用外部模型；运行前需确认数据发送范围。
结果含答案和引用，只写到用户指定的新文件。自动计数不能替代人工事实和引用核验。
"""
import argparse
import datetime
import json
import urllib.error
import urllib.request

NO_ANSWER = "本文未涉及该内容"
# 六篇论文各一题，另有四道概览题和两道无关负控；编号与问题跨轮固定。
CASES = [
    ("O01", 0, "这篇文献讲了什么？", "overview"),
    ("O02", 1, "这篇文献讲了什么？", "overview"),
    ("O03", 2, "这篇文献讲了什么？", "overview"),
    ("O04", 3, "这篇文献讲了什么？", "overview"),
    ("O05", 4, "这篇文献讲了什么？", "overview"),
    ("O06", 5, "这篇文献讲了什么？", "overview"),
    ("O07", 0, "这篇论文主要解决什么问题？", "overview"),
    ("O08", 1, "概括这篇论文的主要贡献。", "overview"),
    ("O09", 2, "总结这篇论文的核心方法。", "overview"),
    ("O10", 3, "这篇论文的主要结论是什么？", "overview"),
    ("N01", 4, "这篇论文介绍了如何烹饪红烧肉吗？", "negative"),
    ("N02", 5, "这篇论文研究火星土壤的铁含量吗？", "negative"),
]


def make_cases(paper_ids):
    if len(paper_ids) != 6 or any(type(p) is not int or p <= 0 for p in paper_ids):
        raise ValueError("必须提供六个正整数论文 ID")
    if len(set(paper_ids)) != 6:
        raise ValueError("六个论文 ID 必须互不相同")
    return [{"id": case_id, "paperId": paper_ids[slot], "question": question, "kind": kind}
            for case_id, slot, question, kind in CASES]


def classify(case, answer, citations):
    refused = NO_ANSWER in answer.strip()
    return {**case, "status": "ok", "answer": answer, "citations": citations,
            "answered": not refused, "citationCount": len(citations),
            "negativePassed": (refused and not citations) if case["kind"] == "negative" else None}


def run_case(case, port):
    data = json.dumps({"paperId": case["paperId"], "question": case["question"],
                       "topK": 3, "maxCitations": 3}).encode("utf-8")
    request = urllib.request.Request(
        "http://127.0.0.1:%d/internal/qa/ask" % port, data=data,
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=35) as response:
            result = json.loads(response.read().decode("utf-8"))
        if (not isinstance(result, dict) or not isinstance(result.get("answer"), str)
                or not result["answer"].strip() or not isinstance(result.get("citations"), list)):
            raise ValueError("响应缺少非空 answer 或 citations")
        row = classify(case, result["answer"], result["citations"])
        row.update({"model": result.get("model"), "elapsedMs": result.get("elapsedMs"),
                    "tokenUsage": result.get("tokenUsage")})
        return row
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        # 不把服务错误计入拒答；只记录异常类型，避免把凭据写入报告。
        return {**case, "status": "error", "errorType": type(exc).__name__,
                "answered": None, "citationCount": None, "negativePassed": None}


def compare(before, after):
    if before.get("label") != "before" or after.get("label") != "after":
        raise ValueError("需要分别提供 before 和 after 结果")
    old, new = before.get("cases"), after.get("cases")
    if not isinstance(old, list) or not isinstance(new, list) or len(old) != len(CASES) or len(new) != len(CASES):
        raise ValueError("题库不完整")
    keys = ("id", "paperId", "question", "kind")
    expected = make_cases([old[i].get("paperId") for i in range(6)])
    if any(any(a.get(k) != b.get(k) or a.get(k) != e[k] for k in keys)
           for a, b, e in zip(old, new, expected)):
        raise ValueError("前后题目、顺序或论文不一致")
    rows = []
    for a, b in zip(old, new):
        rows.append({**{k: a[k] for k in keys},
                     "before": {k: a.get(k) for k in ("status", "answered", "citationCount", "negativePassed")},
                     "after": {k: b.get(k) for k in ("status", "answered", "citationCount", "negativePassed")}})
    return {"cases": rows, "note": "作答与引用数量不是正确性判定；请人工核验答案和引用。"}


def write_new(path, data):
    with open(path, "x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("--paper-ids", type=int, nargs=6, required=True)
    run.add_argument("--label", choices=("before", "after"), required=True)
    run.add_argument("--port", type=int, default=8000, choices=range(1, 65536), metavar="PORT")
    run.add_argument("--out", required=True)
    comp = commands.add_parser("compare")
    comp.add_argument("--before", required=True)
    comp.add_argument("--after", required=True)
    comp.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.command == "run":
        cases = make_cases(args.paper_ids)
        # 先占位，避免模型调用之后才发现文件已存在。
        with open(args.out, "x", encoding="utf-8") as output:
            report = {"label": args.label, "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                      "cases": [run_case(case, args.port) for case in cases]}
            json.dump(report, output, ensure_ascii=False, indent=2)
            output.write("\n")
    else:
        with open(args.before, encoding="utf-8") as f:
            before = json.load(f)
        with open(args.after, encoding="utf-8") as f:
            after = json.load(f)
        write_new(args.out, compare(before, after))


if __name__ == "__main__":
    main()
