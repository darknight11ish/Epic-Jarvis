#!/usr/bin/env python3
"""measure_tool_routing_baseline.py - PR0: read-only baseline of today's tool diet.

WHAT THIS IS. The amended rulings of 2026-11-29 13:20 PT ordered PR0: measure the
CURRENT selector on the 40-prompt corpus (``tools/tool_routing_prompts.json``)
before any behaviour change, so PR2/PR3 have a real comparator. This script only
READS: it imports the backend modules, reads the config the same way a turn does,
runs ``jarvis_agent.tool_diet_selection`` for every prompt, and prints what the
model would be shown and at what token cost. It never calls a model, never opens
a socket, and never writes anything unless asked (``--json`` / ``--markdown``).

HOW THE READ WORKS. The config comes from ``jarvis_framework.load_framework()``
(the same function a turn uses), so it honours ``JARVIS_CONFIG_DIR``. Pass
``--config-dir`` to point at a config folder (on the owner's PC the live folder is
the one that holds the real 46-tool list); with no flag, whatever the environment
already names is used. The enabled set is then filtered through
``jarvis_agent.offered_tools`` - the same per-feature filter a turn applies - so
"allowed" here means "could be shown to the model", not "listed in the config".

WHAT IT REPORTS. Per prompt: the selected tool count, the schema token cost by
the repo's own counter (``tool_text_tokens``), the selector's ``fallback`` flag,
``matched``/``named`` counts, whether it looks multi-step, which expected tools
are missing, which are OFF, and which selected tools were not expected. Aggregates
cover the fallback explosion (count + tokens), the lost-tool count, the mis-fires,
and the OFF-tool hints that explain each fallback. It also prints what the fallback
would have selected with the whole registry allowed, and the price of the minimal
escape set PR2 proposes (``more_tools`` plus the core tools), so the report's
"14,500 -> ~N tokens" claim is measured rather than asserted.

USAGE (from the repository root, with JARVIS_BACKEND cleared):

    py -3 -B tools/measure_tool_routing_baseline.py --selftest
    py -3 -B tools/measure_tool_routing_baseline.py \\
        --config-dir "C:\\Users\\pcadmin\\Documents\\Claude\\Open jarvis files\\Desktop program"
    py -3 -B tools/measure_tool_routing_baseline.py --json .dsh-scratch/tool-routing-ab/baseline.json

DETERMINISTIC. No clock, network or randomness enters the numbers; the same tree
and config give the same table. (``--json`` records a measured_at timestamp beside
the numbers; it is metadata, not an input.)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BACKEND = REPO / "backend"
BASE = REPO / "jarvis-backend"
CORPUS_DEFAULT = REPO / "tools" / "tool_routing_prompts.json"

KINDS = ("read", "act", "multi_step", "chitchat", "off_capability", "past_failure")


def _add_paths() -> None:
    for path in (BACKEND, BASE):
        if path.is_dir() and str(path) not in sys.path:
            sys.path.insert(0, str(path))


def load_corpus(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        corpus = json.load(handle)
    if not isinstance(corpus, dict):
        raise SystemExit(f"{path}: top level must be an object")
    return corpus


def validate(corpus: dict, agent, quick) -> list:
    """Every problem with the corpus, as plain sentences. Empty means good."""
    problems = []
    prompts = corpus.get("prompts")
    if not isinstance(prompts, list):
        return ["prompts must be a list"]
    if len(prompts) != 40:
        problems.append(f"expected 40 prompts, found {len(prompts)}")
    areas = [a for a in quick._TOOL_AREA_ORDER if a != "Other"]
    seen_ids, seen_areas = set(), set()
    for index, row in enumerate(prompts, start=1):
        where = f"prompt #{index} ({row.get('id')!r})"
        if not isinstance(row, dict):
            problems.append(f"{where}: not an object")
            continue
        for key in ("id", "prompt", "expected_tools", "group", "kind"):
            if key not in row:
                problems.append(f"{where}: missing {key!r}")
        rid = str(row.get("id") or "")
        if not rid:
            problems.append(f"{where}: empty id")
        elif rid in seen_ids:
            problems.append(f"{where}: duplicate id")
        seen_ids.add(rid)
        text = str(row.get("prompt") or "").strip()
        if not text:
            problems.append(f"{where}: empty prompt")
        expected = row.get("expected_tools")
        if not isinstance(expected, list):
            problems.append(f"{where}: expected_tools must be a list")
            expected = []
        for name in expected:
            if name not in agent.TOOLS:
                problems.append(f"{where}: expected_tools names {name!r}, which is not a real tool")
        group = str(row.get("group") or "")
        if group not in areas:
            problems.append(f"{where}: group {group!r} is not one of the 16 chat areas")
        else:
            seen_areas.add(group)
        if row.get("kind") not in KINDS:
            problems.append(f"{where}: kind {row.get('kind')!r} is not one of {KINDS}")
    missing = [a for a in areas if a not in seen_areas]
    if missing:
        problems.append("no prompt covers these chat areas: " + ", ".join(missing))
    return problems


def frame_escape_tokens(agent, allowed: list) -> tuple:
    """(more_tools schema tokens, allowed core tokens) - PR2's proposed floor."""
    groups = [g for g, _what, members in agent.TOOL_GROUPS
              if any(name in allowed for name in members)]
    try:
        schema = agent.more_tools_schema(groups)
        more_tools_tokens = agent.estimate_tokens(schema)
    except Exception:                        # noqa: BLE001 - older/other tree
        more_tools_tokens = None
    core = [name for name in agent.CORE_TOOLS if name in allowed]
    core_tokens = agent.tool_text_tokens(core) if core else 0
    return more_tools_tokens, core_tokens


def measure(corpus: dict, agent, framework, quick, config_label: str) -> dict:
    enabled = set(agent.enabled_tools_for_turn())
    try:
        config_path = str(framework.config_path())
    except Exception:                        # noqa: BLE001 - reporting only
        config_path = ""
    allowed = [name for name in agent.offered_tools(enabled)]
    off_tools = [name for name in agent.TOOLS if name not in set(allowed)]
    unknown = sorted(name for name in enabled if name not in agent.TOOLS)
    hints = getattr(agent, "_TOOL_HINTS_RX", {}) or {}

    rows = []
    for row in corpus.get("prompts") or []:
        prompt = str(row.get("prompt") or "")
        expected = [str(n) for n in (row.get("expected_tools") or [])]
        expected_set = set(expected)
        selection = agent.tool_diet_selection(prompt, allowed)
        selected = list(selection.get("tools") or [])
        selected_set = set(selected)
        expected_allowed = [n for n in expected if n in allowed]
        expected_off = [n for n in expected if n not in allowed]
        missing = [n for n in expected_allowed if n not in selected_set]
        extras = [n for n in selected if n not in expected_set]
        fallback = bool(selection.get("fallback"))
        # Which OFF tools' own hints would have matched - the fallback's cause.
        low = prompt.lower()
        off_matches = []
        for name in off_tools:
            patterns = hints.get(name) or ()
            if any(rx.search(low) for rx in patterns):
                off_matches.append(name)
        # What the fallback hides: the selection if the whole registry were allowed.
        all_90 = None
        if fallback:
            whole = agent.tool_diet_selection(prompt, list(agent.TOOLS))
            whole_tools = list(whole.get("tools") or [])
            all_90 = {"tools": whole_tools,
                      "tokens": agent.tool_text_tokens(whole_tools)}
        rows.append({
            "id": row.get("id"),
            "kind": row.get("kind"),
            "group": row.get("group"),
            "expected_tools": expected,
            "expected_off": expected_off,
            "selected": selected,
            "selected_count": len(selected),
            "tokens": agent.tool_text_tokens(selected),
            "fallback": fallback,
            "matched": selection.get("matched"),
            "named": selection.get("named"),
            "multi_step": bool(agent.looks_multi_step(prompt)),
            "missing_expected": missing,
            "extras": extras,
            "off_hint_matches": off_matches,
            "all_90": all_90,
        })

    fallback_rows = [r for r in rows if r["fallback"]]
    fallback_off_rows = [r for r in fallback_rows if r["off_hint_matches"]]
    fallback_unknown_rows = [r for r in fallback_rows if not r["off_hint_matches"]]
    lost_rows = [r for r in rows if r["missing_expected"]]
    extras_rows = [r for r in rows if r["extras"]]
    off_expected_rows = [r for r in rows if r["expected_off"]]
    more_tools_tokens, core_tokens = frame_escape_tokens(agent, allowed)
    enabled_schema_tokens = agent.tool_text_tokens([n for n in enabled if n in agent.TOOLS])
    worst = max(rows, key=lambda r: r["tokens"]) if rows else None
    kinds = {}
    for row in rows:
        kind = row["kind"]
        bucket = kinds.setdefault(kind, {"count": 0, "tokens": 0, "fallback": 0})
        bucket["count"] += 1
        bucket["tokens"] += row["tokens"]
        bucket["fallback"] += 1 if row["fallback"] else 0
    areas = {}
    for row in rows:
        areas[row["group"]] = areas.get(row["group"], 0) + 1

    return {
        "config": {
            "label": config_label,
            "jarvis_config_dir": os.environ.get("JARVIS_CONFIG_DIR", ""),
            "config_path": config_path,
            "enabled": len(enabled),
            "allowed": len(allowed),
            "off": len(off_tools),
            "unknown_configured": unknown,
        },
        "rows": rows,
        "aggregate": {
            "prompts": len(rows),
            "tokens_total": sum(r["tokens"] for r in rows),
            "tokens_average": round(sum(r["tokens"] for r in rows) / len(rows), 1) if rows else 0,
            "tokens_worst": None if worst is None else {
                "id": worst["id"], "prompt": next((str(p.get("prompt")) for p in corpus["prompts"]
                                                  if p.get("id") == worst["id"]), ""),
                "tokens": worst["tokens"], "selected": worst["selected_count"]},
            "fallback_count": len(fallback_rows),
            "fallback_ids": [r["id"] for r in fallback_rows],
            "fallback_tokens_total": sum(r["tokens"] for r in fallback_rows),
            "lost_expected_count": len(lost_rows),
            "lost_expected_ids": [r["id"] for r in lost_rows],
            "extras_count": len(extras_rows),
            "extras_ids": [r["id"] for r in extras_rows],
            "off_expected_count": len(off_expected_rows),
            "off_expected_ids": [r["id"] for r in off_expected_rows],
            "fallback_off_count": len(fallback_off_rows),
            "fallback_off_ids": [r["id"] for r in fallback_off_rows],
            "fallback_unknown_count": len(fallback_unknown_rows),
            "fallback_unknown_ids": [r["id"] for r in fallback_unknown_rows],
            "enabled_schema_tokens": enabled_schema_tokens,
            "more_tools_tokens": more_tools_tokens,
            "core_tokens": core_tokens,
            "kinds": kinds,
            "areas": areas,
        },
    }


def print_table(result: dict) -> None:
    cfg = result["config"]
    agg = result["aggregate"]
    print("CONFIG")
    print(f"  source: {cfg['label']}")
    print(f"  JARVIS_CONFIG_DIR: {cfg['jarvis_config_dir'] or '(unset - default config)'}")
    print(f"  config file: {cfg['config_path'] or '(unknown)'}")
    print(f"  enabled in config: {cfg['enabled']}   offered to the model: {cfg['allowed']}"
          f"   built-in but off: {cfg['off']}")
    if cfg["unknown_configured"]:
        print("  configured names that are not tools: " + ", ".join(cfg["unknown_configured"]))
    print()
    print(f"{'id':<4} {'kind':<15} {'area':<26} {'sel':>3} {'tok':>6} {'fb':<2}"
          f" {'mt':<2} {'miss':<12} {'extras'}")
    for row in result["rows"]:
        print(f"{row['id']:<4} {row['kind']:<15} {row['group']:<26} {row['selected_count']:>3}"
              f" {row['tokens']:>6} {'Y' if row['fallback'] else '-':<2}"
              f" {'Y' if row['multi_step'] else '-':<2}"
              f" {','.join(row['missing_expected'])[:12]:<12}"
              f" {','.join(row['extras'])[:44]}")
    print()
    print("AGGREGATE")
    print(f"  prompts: {agg['prompts']}")
    print(f"  schema tokens: total {agg['tokens_total']}   average {agg['tokens_average']}"
          f"   worst {agg['tokens_worst']['tokens']} ({agg['tokens_worst']['id']},"
          f" {agg['tokens_worst']['selected']} tools)")
    print(f"  fallback (all allowed schemas dumped): {agg['fallback_count']} prompts,"
          f" {agg['fallback_tokens_total']} tokens   ids: {', '.join(agg['fallback_ids'])}")
    print(f"  fallback caused by OFF-tool hints: {agg['fallback_off_count']} prompts"
          f"   ids: {', '.join(agg['fallback_off_ids'])}")
    print(f"  fallback with no hint match at all: {agg['fallback_unknown_count']} prompts"
          f"   ids: {', '.join(agg['fallback_unknown_ids'])}")
    print(f"  enabled schemas if all enabled were sent: {agg['enabled_schema_tokens']} tokens")
    print(f"  expected tool missing from the selection: {agg['lost_expected_count']} prompts"
          f"   ids: {', '.join(agg['lost_expected_ids'])}")
    print(f"  selection contains an unexpected tool: {agg['extras_count']} prompts"
          f"   ids: {', '.join(agg['extras_ids'])}")
    print(f"  prompts whose expected tool is built in but OFF: {agg['off_expected_count']}"
          f"   ids: {', '.join(agg['off_expected_ids'])}")
    print(f"  PR2 floor: more_tools schema {agg['more_tools_tokens']} tokens + allowed core"
          f" {agg['core_tokens']} tokens")
    print()
    print("FALLBACK CAUSES (OFF-tool hints that matched, and what all-90 would show)")
    for row in result["rows"]:
        if not row["fallback"]:
            continue
        whole = row["all_90"] or {}
        print(f"  {row['id']}: off-tool hints matched: {', '.join(row['off_hint_matches']) or '(none)'}")
        print(f"       all 90 allowed would select {len(whole.get('tools') or [])} tool(s),"
              f" {whole.get('tokens')} tokens: {', '.join(whole.get('tools') or [])[:110]}")
    print()
    print("PER KIND")
    for kind, bucket in sorted(agg["kinds"].items()):
        print(f"  {kind:<15} prompts {bucket['count']:>2}   tokens {bucket['tokens']:>6}"
              f"   fallbacks {bucket['fallback']}")
    print()
    print("AREAS COVERED")
    for area, count in agg["areas"].items():
        print(f"  {area:<28} {count}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Read-only baseline of today's tool diet.")
    parser.add_argument("--corpus", default=str(CORPUS_DEFAULT))
    parser.add_argument("--config-dir", default="",
                        help="sets JARVIS_CONFIG_DIR before the config is read")
    parser.add_argument("--json", default="", help="write the full result as JSON here")
    parser.add_argument("--markdown", default="", help="write the per-prompt table as Markdown here")
    parser.add_argument("--selftest", action="store_true",
                        help="validate the corpus only, then exit")
    args = parser.parse_args(argv)
    if args.config_dir:
        os.environ["JARVIS_CONFIG_DIR"] = str(Path(args.config_dir))
    _add_paths()
    import jarvis_agent as agent          # noqa: E402 - after the path is ready
    import jarvis_framework as framework  # noqa: E402
    import jarvis_quick as quick          # noqa: E402

    corpus_path = Path(args.corpus)
    if not corpus_path.is_file():
        print(f"BLOCKED: no corpus at {corpus_path}")
        return 2
    corpus = load_corpus(corpus_path)
    problems = validate(corpus, agent, quick)
    if problems:
        print("SELFTEST FAILED:")
        for problem in problems:
            print("  - " + problem)
        return 1
    if args.selftest:
        print(f"SELFTEST OK: 40 prompts, {len(agent.TOOLS)} real tools,"
              f" all 16 chat areas covered, kinds valid")
        return 0

    config_label = "jarvis_framework.load_framework()"
    result = measure(corpus, agent, framework, quick, config_label)
    print_table(result)
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        import datetime
        result["measured_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        out.write_text(json.dumps(result, indent=2, sort_keys=False) + "\n", encoding="utf-8")
        print(f"\nwrote {out}")
    if args.markdown:
        out = Path(args.markdown)
        out.parent.mkdir(parents=True, exist_ok=True)
        lines = ["| id | kind | area | tools | tokens | fallback | expected missing | unexpected selected |",
                 "|---|---|---|---|---|---|---|---|"]
        for row in result["rows"]:
            lines.append("| {id} | {kind} | {group} | {n} | {tok} | {fb} | {miss} | {extra} |".format(
                id=row["id"], kind=row["kind"], group=row["group"],
                n=row["selected_count"], tok=row["tokens"],
                fb="YES" if row["fallback"] else "",
                miss=", ".join(row["missing_expected"]), extra=", ".join(row["extras"])))
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())


