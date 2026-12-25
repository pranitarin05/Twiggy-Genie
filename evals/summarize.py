from __future__ import annotations

import json
import statistics
from pathlib import Path

from evals.run_evals import model_rates

ROOT = Path(__file__).resolve().parent.parent
INTENTS = json.loads((ROOT / "data" / "intents.json").read_text(encoding="utf-8"))
RESULTS = ROOT / "evals" / "results"


def main() -> None:
    by_id: dict[int, dict] = {}
    for row in json.loads((RESULTS / "aborted_run_rows.json").read_text(encoding="utf-8")):
        by_id[row["id"]] = row
    for line in (RESULTS / "final_rows.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            row.setdefault("model", "openai/gpt-oss-120b")
            by_id[row["id"]] = row
    for name in ("run_73eb35ef.json", "run_ea2c4045.json"):
        payload = json.loads((RESULTS / name).read_text(encoding="utf-8"))
        row = payload["results"][0]
        row["model"] = payload["model"]
        by_id[row["id"]] = row

    rows = []
    for intent in INTENTS:
        row = dict(by_id[intent["id"]])
        row["text"] = intent["text"]
        in_rate, out_rate = model_rates(row["model"])
        row["cost_usd"] = round(
            row["prompt_tokens"] / 1_000_000 * in_rate
            + row["completion_tokens"] / 1_000_000 * out_rate,
            6,
        )
        rows.append(row)

    violations: dict[str, int] = {}
    for r in rows:
        for v in r["violations"]:
            violations[v] = violations.get(v, 0) + 1
    summary = {
        "intents": len(rows),
        "task_success": sum(r["success"] for r in rows),
        "task_success_rate": round(sum(r["success"] for r in rows) / len(rows), 4),
        "constraint_violations": violations,
        "avg_tool_calls": round(statistics.mean(r["tool_calls"] for r in rows), 2),
        "avg_latency_s": round(statistics.mean(r["latency_s"] for r in rows), 2),
        "total_prompt_tokens": sum(r["prompt_tokens"] for r in rows),
        "total_completion_tokens": sum(r["completion_tokens"] for r in rows),
        "total_cost_usd": round(sum(r["cost_usd"] for r in rows), 6),
        "avg_cost_usd": round(statistics.mean(r["cost_usd"] for r in rows), 6),
        "models": sorted({r["model"] for r in rows}),
        "failures": [
            {"id": r["id"], "violations": r["violations"], "text": r["text"]}
            for r in rows
            if not r["success"]
        ],
        "results": rows,
    }
    out = RESULTS / "final_summary.json"
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    for key in (
        "intents", "task_success", "task_success_rate", "constraint_violations",
        "avg_tool_calls", "avg_latency_s", "total_prompt_tokens", "total_completion_tokens",
        "total_cost_usd", "avg_cost_usd", "models", "failures",
    ):
        print(f"{key}: {summary[key]}")
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
