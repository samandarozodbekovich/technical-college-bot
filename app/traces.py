"""TRACES — a record of what the agent did (observability).

The core advice of AI engineers: "don't change the prompt on a hunch, read real
conversations first". One JSON line is written per message: the question, the tools
the agent called, the answer, how long it took, the admin's decision.
File: data/traces.jsonl (not in git — it contains user messages).

Read:  python -m app.traces          (last 20 records)
Also handy for Excel/pandas: pd.read_json("data/traces.jsonl", lines=True)
"""
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# On serverless hosting the project folder is read-only: set TRACES_PATH=/tmp/traces.jsonl
# (temporary there; the same lines are also visible in the hosting's logs).
TRACE_PATH = Path(os.getenv("TRACES_PATH") or Path(__file__).resolve().parent.parent / "data" / "traces.jsonl")
log = logging.getLogger(__name__)


def write(event: str, **fields) -> None:
    row = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, **fields}
    line = json.dumps(row, ensure_ascii=False)
    try:
        with TRACE_PATH.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:  # a trace must never stop a reply
        log.info("trace %s", line)


def tool_calls(contents) -> list[dict]:
    """Extracts the tool calls the model requested from a slice of the history."""
    return [
        {"name": p.function_call.name, "args": dict(p.function_call.args or {})}
        for c in contents if c.role == "model"
        for p in (c.parts or []) if p.function_call
    ]


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    lines = TRACE_PATH.read_text(encoding="utf-8").splitlines() if TRACE_PATH.exists() else []
    for line in lines[-n:]:
        r = json.loads(line)
        if r["event"] == "answer":
            tools = ", ".join(t["name"] for t in r.get("tools", [])) or "-"
            print(f"{r['ts']} {r['platform']:<9} {r.get('ms', 0):>5}ms tools=[{tools}]\n  Q: {r['question'][:100]}\n  A: {r['answer'][:150]}")
        else:
            print(f"{r['ts']} {r['event']}: {json.dumps({k: v for k, v in r.items() if k not in ('ts', 'event')}, ensure_ascii=False)[:200]}")
