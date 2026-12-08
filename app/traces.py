"""TRACE'LAR — agent nima qilganining yozuvi (observability).

AI muhandislarining asosiy maslahati: "promptni taxmin bilan o'zgartirmang, avval
haqiqiy suhbatlarni o'qing". Har bir xabar uchun bitta JSON qator yoziladi:
savol, agent chaqirgan toollar, javob, qancha vaqt ketdi, admin qarori.
Fayl: data/traces.jsonl (git'ga tushmaydi — ichida foydalanuvchi xabarlari bor).

O'qish:  python -m app.traces          (oxirgi 20 ta yozuv)
Excel/pandas uchun ham qulay: pd.read_json("data/traces.jsonl", lines=True)
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

TRACE_PATH = Path(__file__).resolve().parent.parent / "data" / "traces.jsonl"


def write(event: str, **fields) -> None:
    row = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, **fields}
    with TRACE_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def tool_calls(contents) -> list[dict]:
    """Tarixning bir bo'lagidan model so'ragan tool chaqiruvlarini ajratadi."""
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
            print(f"{r['ts']} {r['platform']:<9} {r.get('ms', 0):>5}ms tools=[{tools}]\n  S: {r['question'][:100]}\n  J: {r['answer'][:150]}")
        else:
            print(f"{r['ts']} {r['event']}: {json.dumps({k: v for k, v in r.items() if k not in ('ts', 'event')}, ensure_ascii=False)[:200]}")
