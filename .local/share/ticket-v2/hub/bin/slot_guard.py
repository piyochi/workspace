#!/usr/bin/env python3
"""hub の PreToolUse(Bash) hook: na-slot で外した枠（slots.json の off）への送信を止める。

止めるもの: na_to.py <番号>・tmux send-keys -t <ペイン>・codex_send.py … <ペイン> のうち、
off の枠（Claude の奇数枠が off なら組の Codex の偶数枠も）に向けたもの。
画面を読むだけ（capture-pane・show）やタイトルの付け替えは止めない。
個人の hub 専用（~/www/ticket_v2_hub/.claude/settings.local.json から呼ぶ。2026-12-01 ユーザー「offは11だけにしてhook入れて。ただし個人開発のみ」）。
"""
import json
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import slotname as sn  # noqa: E402  （枠の呼び名 [N]/[N-sub]。2026-12-13）

HUB = os.path.expanduser("~/.local/share/ticket-v2/hub")


def off_slots():
    try:
        off = set(int(x) for x in json.load(open(os.path.join(HUB, "slots.json"))).get("off", []))
    except (OSError, ValueError):
        return set()
    return off | {n + 1 for n in off if n % 2 == 1}


def pane_map():
    """{"%21": 11, ...}。ダッシュボードが落ちていれば空（ペイン指定の判定だけ効かない）"""
    try:
        sys.path.insert(0, os.path.join(HUB, "bin"))
        import hub_redmine as hr
        return {s["pane"]: int(s["slot"]) for s in hr.dash_get("/api/panes")["slots"] if s.get("pane")}
    except Exception:
        return {}


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if not re.search(r"na_to\.py|send-keys|codex_send\.py", cmd):
        return 0
    off = off_slots()
    if not off:
        return 0
    hits = set()
    for m in re.finditer(r"na_to\.py(?:\s+-\S+)*\s+(\S+)", cmd):
        o = sn.parse(m.group(1).strip("'\""))
        if o in off:
            hits.add(o)
    panes = re.findall(r"send-keys\b[^;&|\n]*?-t\s+['\"]?(%\d+)", cmd)
    panes += re.findall(r"codex_send\.py[^;&|\n]*?\s['\"]?(%\d+)", cmd)
    if panes:
        pm = pane_map()
        hits |= {pm[p] for p in panes if pm.get(p) in off}
    if not hits:
        return 0
    names = "・".join(sn.label(n) for n in sorted(hits))
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": f"{names} は na-slot で外している枠です（slots.json の off）。送らずに、使ってよいかユーザーに聞いてください。使うならユーザーに `/na-slot on <番号>` を頼む",
    }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
