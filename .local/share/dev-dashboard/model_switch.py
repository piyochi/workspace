#!/usr/bin/env python3
"""枠の Claude のモデル・思考の深さを、作業の移り変わりで選び直すための hook と分類（2026-11-28）。

hub が送るスキルの前には /model・/effort が入る（server.py の send_skill）が、枠の中で Claude が Skill ツールで
次の作業へ進むと（例: hub が送った ct-redmine（sonnet）から ct-review-2pass へ）判定が入らず、最初のモデルのまま走った
（2026-11-27 環境4 #14862・環境5 #14959 のレビューが sonnet のまま。ユーザー「最初に決めたモデルで走るのはまずい」）。

  hook      PreToolUse(Skill)。~/.claude/settings.json に登録（個人設定。全環境に効く）。
            メインの会話が入口のスキルを呼んだら、ダッシュボードの /api/model-switch/request に今のモデル・深さ・会話の大きさ・
            直近のスキルを送る。ダッシュボードが「切り替える」と答えたら Skill の呼び出しを止め、Claude に終わり方を伝える。
            切り替え（/compact・/model・/effort・送り直し）はダッシュボードが行う。ダッシュボードに届かない・hub の枠でない・
            分からないときは何もしない（作業を止めない）
  classify  hub から送ったスキル名の無い指示（na_to.py）を分類してログに残すだけ（切り替えはしない。精度を見てから使う）。
            語句のルールで決まらなければ Haiku（claude -p。設定を読まない）に聞く

ログ: ~/.local/share/ticket-v2/hub/model_switch.log（1行1件の JSON）
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, "cache")
CONFIG = os.path.join(BASE, "config.json")
LOG = os.path.expanduser("~/.local/share/ticket-v2/hub/model_switch.log")
TAIL_BYTES = 2_000_000
# 「直近のスキル」に数えないもの（作業の流れではない操作）
NOT_FLOW = {"model", "effort", "compact", "clear", "context", "ct-handoff", "ct-tmux-title", "artifact-capabilities",
            "artifact-design", "artifact-diagramming", "ct-artifact", "ct-artifact-simple", "na-to"}


def log(rec):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": time.strftime("%F %T"), **rec}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def tail_lines(path):
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            f.seek(max(0, size - TAIL_BYTES))
            return f.read().decode("utf-8", "ignore").splitlines()
    except OSError:
        return []


def pane_cache(pane):
    try:
        with open(os.path.join(CACHE, f"pane-{pane.lstrip('%')}.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def recent_skills(lines, exclude_id=None, limit=8):
    """メインの会話で直近に動いたスキル（新しい順）。ユーザー・hub が打った /スキル と、Claude の Skill ツールの両方。"""
    out = []
    for line in reversed(lines):
        if '"Skill"' not in line and "<command-name>" not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("isSidechain"):
            continue
        c = (d.get("message") or {}).get("content")
        names = []
        if d.get("type") == "user" and isinstance(c, str):
            names = re.findall(r"<command-name>/([\w:.-]+)</command-name>", c)
        elif d.get("type") == "assistant" and isinstance(c, list):
            names = [(x.get("input") or {}).get("skill", "") for x in reversed(c)
                     if isinstance(x, dict) and x.get("type") == "tool_use" and x.get("name") == "Skill" and x.get("id") != exclude_id]
        for n in names:
            n = n.split(":")[-1]
            if n and n not in NOT_FLOW:
                out.append(n)
        if len(out) >= limit:
            break
    return out[:limit]


def current_state(pane, sid, transcript, lines):
    """(モデルの id, 深さ, 会話の大きさ)。statusline の記録が同じ会話のものならそれを使い、無ければ記録ファイルから。"""
    c = pane_cache(pane)
    model = effort = None
    ctx = 0
    if c.get("session_id") == sid:
        model, effort = c.get("model_id") or c.get("model"), c.get("effort")
        u = ((c.get("context_window") or {}).get("current_usage") or {})
        ctx = sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    if not model or not ctx:
        for line in reversed(lines):
            if '"usage"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            m = d.get("message") or {}
            if d.get("isSidechain") or not m.get("usage"):
                continue
            u = m["usage"]
            model = model or m.get("model")
            ctx = ctx or sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
            break
    return model, effort, ctx


def api(path, body, timeout=10):
    cfg = {"port": 8765, "key": ""}
    try:
        with open(CONFIG) as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    url = f"http://127.0.0.1:{cfg['port']}{path}" + (f"?key={cfg['key']}" if cfg.get("key") else "")
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Dashboard": "1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def hook():
    inp = json.load(sys.stdin)
    if inp.get("agent_id") or inp.get("tool_name") != "Skill":
        return
    pane = os.environ.get("TMUX_PANE", "")
    if not pane:
        return
    ti = inp.get("tool_input") or {}
    skill = (ti.get("skill") or "").split(":")[-1]
    if not skill or skill in NOT_FLOW:
        return
    sid, transcript = inp.get("session_id") or "", inp.get("transcript_path") or ""
    lines = tail_lines(transcript)
    model, effort, ctx = current_state(pane, sid, transcript, lines)
    body = {"pane": pane, "session_id": sid, "transcript": transcript, "skill": skill, "args": ti.get("args") or "",
            "model": model, "effort": effort, "ctx": ctx, "recent": recent_skills(lines, inp.get("tool_use_id"))}
    try:
        r = api("/api/model-switch/request", body)
    except Exception as e:  # noqa: BLE001  ダッシュボードが止まっている等。作業は止めない
        log({"kind": "hook-error", "pane": pane, "skill": skill, "error": str(e)[:200]})
        return
    if r.get("action") != "switch":
        return
    cmd = f"/{skill} {body['args']}".strip()
    if r.get("compact"):
        how = (f"ユーザーに確認せず ct-handoff スキルを引数「保存 auto」で実行し、「🔴 次にやる残作業」の先頭に「`{cmd}` を実行する"
               "（モデル切り替えの後）」と書いてください。保存したら作業を続けず、文章を書かずに終えてください。"
               "ダッシュボードが /compact → /model → /effort → /ct-handoff 続きから を送ります。")
    else:
        how = f"文章を書かずに、このまま終えてください。ダッシュボードが /model・/effort を送った後、`{cmd}` を送り直します。"
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": (f"[model-switch] 次のスキル {skill} は {r.get('model')}・{r.get('effort')} で動かすため、"
                                     f"モデルを切り替えます（今は {r.get('cur')}）。{how}")}}, ensure_ascii=False))


# ---- スキル名の無い指示の分類（ログだけ） ----
CONTINUE_WORDS = ("重い処理", "順番", "譲りました", "止まっています", "引数", "wait", "成果物の形", "アーティファクトは")
RULES = [  # (語句の正規表現, MODEL_TABLE の行)。上から順に見る
    (r"レビュー", "pr-turn"),
    (r"コミット", "commit"),
    (r"原因|調査|分析|調べ", "ct-analyze"),
    (r"設計|方式", "ct-architect"),
    (r"計画|手順を立て", "ct-planner"),
]
CATEGORIES = ["pr-turn", "commit", "ct-analyze", "ct-architect", "ct-planner", "ct-issue-docs", "ct-ship-loop",
              "ct-finish", "ct-fix-loop", "ct-redmine", "ct-sweep", "none"]


def ask_haiku(text, recent):
    prompt = ("次は、作業中の AI に届いた指示です。JSON だけで答えてください。\n"
              f"直近のスキル（新しい順）: {', '.join(recent) or 'なし'}\n"
              f"指示: {text[:1500]}\n\n"
              '{"new_task": 今の作業の補足・続き・状況の連絡なら false、別の作業を頼んでいれば true, '
              f'"category": 頼んでいる作業に一番近いもの（{" / ".join(CATEGORIES)}）}}')
    with tempfile.TemporaryDirectory() as d:
        env = {k: v for k, v in os.environ.items() if k not in ("TMUX_PANE", "TMUX")}
        r = subprocess.run(["claude", "-p", "--model", "haiku", "--setting-sources", "", "--strict-mcp-config", "--tools", "",
                            "--output-format", "json", prompt], cwd=d, env=env, capture_output=True, text=True, timeout=120)
    res = json.loads(r.stdout or "{}").get("result") or ""
    m = re.search(r"\{.*\}", res, re.S)
    return json.loads(m.group(0)) if m else {}


def classify(slot, pane, text):
    c = pane_cache(pane)
    lines = tail_lines(c.get("transcript_path") or "")
    recent = recent_skills(lines)
    model, effort, ctx = current_state(pane, c.get("session_id"), c.get("transcript_path"), lines)
    rec = {"kind": "freeform(ログだけ)", "slot": slot, "pane": pane, "text": text[:120], "recent": recent[:3],
           "cur": f"{model}・{effort}", "ctx": ctx}
    if text.startswith("hub から") and any(w in text for w in CONTINUE_WORDS):
        rec.update(by="ルール", new_task=False)
    else:
        hit = next((cat for pat, cat in RULES if re.search(pat, text)), None)
        if hit:
            rec.update(by="ルール", new_task=True, category=hit)
        else:
            try:
                v = ask_haiku(text, recent)
                rec.update(by="haiku", new_task=bool(v.get("new_task")), category=v.get("category"))
            except Exception as e:  # noqa: BLE001
                rec.update(by="haiku-error", error=str(e)[:200])
    if rec.get("new_task") and rec.get("category") not in (None, "none"):
        try:  # 切り替えたら何になるかをダッシュボードに聞く（記録だけ。切り替えない）
            r = api("/api/model-switch/request", {"pane": pane, "session_id": c.get("session_id"), "skill": rec["category"],
                                                  "model": model, "effort": effort, "ctx": ctx, "recent": recent, "dry": True})
            rec.update(would=r.get("action"), would_model=r.get("model"), would_effort=r.get("effort"), why=r.get("why"))
        except Exception as e:  # noqa: BLE001
            rec.update(would="api-error", error=str(e)[:200])
    log(rec)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if mode == "hook":
            hook()
        elif mode == "classify":  # classify <枠> <ペイン> <指示のファイル>
            with open(sys.argv[4], encoding="utf-8") as f:
                text = f.read()
            try:
                os.remove(sys.argv[4])
            except OSError:
                pass
            classify(int(sys.argv[2]), sys.argv[3], text)
    except Exception as e:  # noqa: BLE001  hook は失敗しても作業を止めない
        log({"kind": f"{mode}-error", "error": str(e)[:300]})


if __name__ == "__main__":
    main()
