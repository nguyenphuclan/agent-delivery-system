"""Numbers for comparing two agent pipelines (or skills) on real tickets, from Claude Code session logs.

    python trial_metrics.py <session.jsonl> [--gap-min 10] [--json]

Reads the main session log and every subagent log in `<session>/subagents/*.jsonl` next to it.
Prints: wall time, active time (gaps longer than --gap-min minutes count as waiting on a person),
tokens (new input, cache write, cache read, output) for main and subagents, owner prompts, `note:` lines,
questions the agent asked (AskUserQuestion), human touches (every time a person had to act: start, resume,
steer, relayed, asked, denied — each listed as H1..Hn for the trial log), tool calls, skills and agents used.

Why: "that pipeline costs more tokens" is a claim people make from memory. The log holds the real numbers; this reads
them the same way for both skills, so a comparison uses one yardstick.

Usage rows repeat per content block of one API message, so usage is de-duplicated by message id (the last
row of an id wins). Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

USAGE_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


def _rows(path: Path) -> list[dict]:
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def _ts(row: dict) -> datetime | None:
    t = row.get("timestamp")
    if not t:
        return None
    try:
        return datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        return None


def _content(row: dict) -> list:
    c = (row.get("message") or {}).get("content")
    if isinstance(c, str):
        return [{"type": "text", "text": c}]
    return c if isinstance(c, list) else []


def usage(rows: list[dict]) -> dict[str, int]:
    """Sum usage once per API message id (rows of one message repeat the same usage)."""
    by_id: dict[str, dict] = {}
    anon = 0
    for r in rows:
        if r.get("type") != "assistant":
            continue
        m = r.get("message") or {}
        u = m.get("usage")
        if not isinstance(u, dict):
            continue
        key = m.get("id") or f"anon-{anon}"
        if not m.get("id"):
            anon += 1
        by_id[key] = u
    total = Counter()
    for u in by_id.values():
        for k in USAGE_KEYS:
            total[k] += int(u.get(k) or 0)
    total["api_calls"] = len(by_id)
    return dict(total)


_REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
_CMD = re.compile(r"<command-name>(.*?)</command-name>", re.S)
_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.S)
_DENIED = ("doesn't want to proceed", "was rejected", "permission denied", "user denied")


def _prompt_text(row: dict) -> str | None:
    """What the person typed in a user row, or None for tool results, meta and injected rows.

    A typed prompt can arrive behind a <system-reminder> block (linked-session notes), so those blocks are
    cut first. A slash command arrives as <command-name>/x</command-name><command-args>y</command-args>."""
    if row.get("type") != "user" or row.get("isMeta") or row.get("isSidechain"):
        return None
    parts = _content(row)
    if any(p.get("type") == "tool_result" for p in parts if isinstance(p, dict)):
        return None
    raw = " ".join(p.get("text", "") for p in parts if isinstance(p, dict) and p.get("type") == "text")
    cmd = _CMD.search(raw)
    if cmd:
        args = _ARGS.search(raw)
        return f"{cmd.group(1).strip()} {args.group(1).strip() if args else ''}".strip()
    text = _REMINDER.sub("", raw).strip()
    if not text or text.startswith("<"):
        return None
    return text


def owner_prompts(rows: list[dict]) -> list[str]:
    """Text the person typed: a user row with text and no tool_result, not a meta / injected row."""
    return [t for t in (_prompt_text(r) for r in rows) if t]


def human_touches(rows: list[dict]) -> list[dict]:
    """Every time a person had to act for the run to go on, in log order.

    kinds: start (first prompt or relayed brief) · resume (a later slash command) · steer (any other typed
    prompt) · relayed (another session passed the owner's words in) · asked (the agent asked with
    AskUserQuestion; wait_min = minutes until the answer) · denied (a tool call the person refused).
    A `note:` line is the owner's trial note, not a touch. Subagent hand-backs are not touches.
    Why the person was needed, and whether it was avoidable, is judged by hand in the trial log."""
    out: list[dict] = []
    asks: dict[str, dict] = {}
    for r in rows:
        ts = _ts(r)
        when = ts.isoformat(timespec="seconds") if ts else None
        if r.get("type") == "assistant":
            for p in _content(r):
                if isinstance(p, dict) and p.get("type") == "tool_use" and p.get("name") == "AskUserQuestion":
                    qs = (p.get("input") or {}).get("questions") or []
                    q = " | ".join(str(x.get("question", "")) for x in qs if isinstance(x, dict))
                    t = {"kind": "asked", "when": when, "wait_min": None, "text": q[:200], "_ts": ts}
                    asks[p.get("id")] = t
                    out.append(t)
            continue
        if r.get("type") != "user" or r.get("isSidechain"):
            continue
        parts = _content(r)
        results = [p for p in parts if isinstance(p, dict) and p.get("type") == "tool_result"]
        for p in results:
            ask = asks.get(p.get("tool_use_id"))
            if ask is not None and ask["wait_min"] is None and ts and ask["_ts"]:
                ask["wait_min"] = round((ts - ask["_ts"]).total_seconds() / 60, 1)
            body = p.get("content")
            body = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
            if p.get("is_error") and ask is None and any(d in body.lower() for d in _DENIED):
                out.append({"kind": "denied", "when": when, "wait_min": None, "text": body[:200]})
        if results:
            continue
        if r.get("isMeta"):
            raw = " ".join(p.get("text", "") for p in parts if isinstance(p, dict))
            if "<cross-session-message" in raw:
                kind = "start" if not out else "relayed"
                body = re.sub(r"<[^>]+>", " ", raw.split("<cross-session-message", 1)[1].split(">", 1)[-1])
                out.append({"kind": kind, "when": when, "wait_min": None, "text": " ".join(body.split())[:200]})
            continue
        text = _prompt_text(r)
        if not text or text.lower().startswith("note:"):
            continue
        kind = "start" if not out else ("resume" if text.startswith("/") else "steer")
        out.append({"kind": kind, "when": when, "wait_min": None, "text": text[:200]})
    for t in out:
        t.pop("_ts", None)
        t["text"] = " ".join(t["text"].split())
    return out


def tool_calls(rows: list[dict]) -> tuple[Counter, list[str], list[str]]:
    names, skills, agents = Counter(), [], []
    for r in rows:
        if r.get("type") != "assistant":
            continue
        for p in _content(r):
            if not isinstance(p, dict) or p.get("type") != "tool_use":
                continue
            n = p.get("name", "?")
            names[n] += 1
            inp = p.get("input") or {}
            if n == "Skill":
                skills.append(str(inp.get("skill") or inp.get("name") or "?"))
            elif n in ("Agent", "Task"):
                agents.append(str(inp.get("subagent_type") or inp.get("description") or "?"))
    return names, skills, agents


def times(rows: list[dict], gap_min: float) -> dict:
    stamps = sorted(t for t in (_ts(r) for r in rows) if t)
    if not stamps:
        return {"start": None, "end": None, "wall_min": 0.0, "active_min": 0.0, "waits": 0}
    active, waits = 0.0, 0
    for a, b in zip(stamps, stamps[1:]):
        gap = (b - a).total_seconds() / 60
        if gap > gap_min:
            waits += 1
        else:
            active += gap
    return {"start": stamps[0].isoformat(timespec="seconds"), "end": stamps[-1].isoformat(timespec="seconds"),
            "wall_min": round((stamps[-1] - stamps[0]).total_seconds() / 60, 1),
            "active_min": round(active, 1), "waits": waits}


def measure(session: Path, gap_min: float = 10.0) -> dict:
    main = _rows(session)
    sub_dir = session.with_suffix("") / "subagents"
    subs = [_rows(p) for p in sorted(sub_dir.glob("*.jsonl"))] if sub_dir.is_dir() else []
    sub_rows = [r for s in subs for r in s]
    prompts = owner_prompts(main)
    touches = human_touches(main)
    names, skills, agents = tool_calls(main)
    s_names, s_skills, _ = tool_calls(sub_rows)
    return {
        "session": session.stem,
        "time": times(main + sub_rows, gap_min),
        "tokens_main": usage(main),
        "tokens_subagents": usage(sub_rows),
        "subagent_logs": len(subs),
        "owner_prompts": len(prompts),
        "notes": [p for p in prompts if p.lower().startswith("note:")],
        "agent_questions": names.get("AskUserQuestion", 0),
        "human_touches": len(touches),
        "touch_kinds": dict(Counter(t["kind"] for t in touches)),
        "touch_wait_min": round(sum(t["wait_min"] or 0 for t in touches), 1),
        "touches": touches,
        "tool_calls_main": dict(names.most_common(12)),
        "tool_calls_subagents": dict(s_names.most_common(8)),
        "skills": skills + s_skills,
        "agents": agents,
    }


def _fmt(n: int) -> str:
    return f"{n / 1000:,.1f}k" if n >= 1000 else str(n)


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("session", type=Path)
    ap.add_argument("--gap-min", type=float, default=10.0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if not a.session.is_file():
        print(f"no such log: {a.session}", file=sys.stderr)
        return 2
    m = measure(a.session, a.gap_min)
    if a.json:
        print(json.dumps(m, indent=2, ensure_ascii=False))
        return 0
    t = m["time"]
    print(f"TRIAL METRICS  {m['session']}")
    print(f"  time      {t['start']} -> {t['end']}  wall {t['wall_min']} min · active {t['active_min']} min · "
          f"{t['waits']} wait(s) > {a.gap_min:g} min")
    for label, u in (("main", m["tokens_main"]), (f"subagents ({m['subagent_logs']})", m["tokens_subagents"])):
        print(f"  tokens {label:<16} new {_fmt(u.get('input_tokens', 0))} · cache write "
              f"{_fmt(u.get('cache_creation_input_tokens', 0))} · cache read {_fmt(u.get('cache_read_input_tokens', 0))}"
              f" · output {_fmt(u.get('output_tokens', 0))} · {u.get('api_calls', 0)} calls")
    print(f"  owner     {m['owner_prompts']} prompt(s) · agent asked {m['agent_questions']} question(s) · "
          f"{len(m['notes'])} note(s)")
    print(f"  human     {m['human_touches']} touch(es) {m['touch_kinds']} · agent waited "
          f"{m['touch_wait_min']} min on asked answers")
    for i, t in enumerate(m["touches"], 1):
        w = f" ({t['wait_min']} min)" if t["wait_min"] is not None else ""
        print(f"    H{i:<3} {t['when'] or '-'} {t['kind']:<7}{w} {t['text'][:110]}")
    print(f"  skills    {', '.join(m['skills']) or '-'}")
    print(f"  agents    {', '.join(m['agents']) or '-'}")
    print(f"  tools     {m['tool_calls_main']}")
    for n in m["notes"]:
        print(f"  note      {n[:160]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
