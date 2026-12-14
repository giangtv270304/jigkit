#!/usr/bin/env python3
"""Count the tokens Claude Code spent, per session, per agent and per model, from transcripts.

Usage:
  tokens.py [--days N] [--grep TEXT] [--projects DIR]

Reads ~/.claude/projects/*/*.jsonl changed in the last N days (default 1) and each session's subagents/agent-*.jsonl,
which carry the agent type in agent-*.meta.json. --grep keeps only sessions whose main transcript contains TEXT
(for example a task slug). A Herdr pane is its own session, so it shows up as "main" of its own row.

Columns: input, cache read, cache write, output, and "weighted": input-equivalent tokens with cache read x0.1,
cache write x1.25 (5 minutes) or x2 (1 hour), output x5, the ratios of Anthropic's list prices. Compare weighted
numbers only within one model; models differ in price.
"""
import argparse
import glob
import json
import os
import sys
import time

FIELDS = ("input", "cache_read", "cache_write", "output")


def empty():
    return {"calls": 0, "input": 0, "cache_read": 0, "cache_write": 0, "output": 0, "weighted": 0.0}


def usage_of(usage):
    parts = usage.get("iterations") or [usage]
    out = dict.fromkeys(FIELDS, 0)
    weighted = 0.0
    for u in parts:
        inp = u.get("input_tokens") or 0
        read = u.get("cache_read_input_tokens") or 0
        write = u.get("cache_creation_input_tokens") or 0
        outp = u.get("output_tokens") or 0
        split = u.get("cache_creation") or {}
        hour = min(split.get("ephemeral_1h_input_tokens") or 0, write)
        out["input"] += inp
        out["cache_read"] += read
        out["cache_write"] += write
        out["output"] += outp
        weighted += inp + read * 0.1 + (write - hour) * 1.25 + hour * 2 + outp * 5
    return out, weighted


def add(total, usage, weighted):
    total["calls"] += 1
    for k in FIELDS:
        total[k] += usage[k]
    total["weighted"] += weighted


def read_transcript(path, label, table):
    seen = set()
    for line in open(path, encoding="utf-8", errors="ignore"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") != "assistant":
            continue
        msg = d.get("message") or {}
        usage = msg.get("usage")
        if not usage:
            continue
        key = msg.get("id") or d.get("requestId") or d.get("uuid")
        if key in seen:
            continue
        seen.add(key)
        model = msg.get("model") or "?"
        if model == "<synthetic>":
            continue
        counted, weighted = usage_of(usage)
        add(table.setdefault((label, model), empty()), counted, weighted)


def agent_label(agent_file):
    meta = agent_file[: -len(".jsonl")] + ".meta.json"
    try:
        return json.load(open(meta, encoding="utf-8")).get("agentType") or "subagent"
    except (OSError, ValueError):
        return "subagent"


def session_table(main_file):
    table = {}
    read_transcript(main_file, "main", table)
    for f in sorted(glob.glob(os.path.join(main_file[: -len(".jsonl")], "subagents", "agent-*.jsonl"))):
        read_transcript(f, agent_label(f), table)
    return table


def fmt(n):
    n = int(round(n))
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.0f}k"
    return str(n)


def print_table(title, table):
    print(title)
    print(f"  {'agent':<22} {'model':<20} {'calls':>6} {'input':>8} {'c.read':>8} {'c.write':>8} {'output':>8} {'weighted':>9}")
    rows = sorted(table.items(), key=lambda kv: -kv[1]["weighted"])
    for (label, model), t in rows:
        print(f"  {label:<22} {model:<20} {t['calls']:>6} {fmt(t['input']):>8} {fmt(t['cache_read']):>8} "
              f"{fmt(t['cache_write']):>8} {fmt(t['output']):>8} {fmt(t['weighted']):>9}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=float, default=1)
    p.add_argument("--grep")
    p.add_argument("--projects", default=os.path.expanduser("~/.claude/projects"))
    a = p.parse_args()

    since = time.time() - a.days * 86400
    files = sorted((f for f in glob.glob(os.path.join(a.projects, "*", "*.jsonl")) if os.path.getmtime(f) >= since),
                   key=os.path.getmtime)
    total, sessions = {}, 0
    for f in files:
        if a.grep and a.grep not in open(f, encoding="utf-8", errors="ignore").read():
            continue
        table = session_table(f)
        if not table:
            continue
        sessions += 1
        print_table(f"## session {os.path.basename(f)[:8]}", table)
        for key, t in table.items():
            agg = total.setdefault(key, empty())
            for k in ("calls", *FIELDS, "weighted"):
                agg[k] += t[k]
    if not sessions:
        print("# no sessions with token usage")
        return
    print_table(f"# total over {sessions} sessions", total)
    by_label = {}
    for (label, _), t in total.items():
        by_label[label] = by_label.get(label, 0) + t["weighted"]
    whole = sum(by_label.values()) or 1
    share = ", ".join(f"{k} {v / whole:.0%}" for k, v in sorted(by_label.items(), key=lambda kv: -kv[1]))
    print(f"# weighted share by agent: {share}")


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        sys.exit(0)
