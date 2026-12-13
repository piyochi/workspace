#!/usr/bin/env python3
"""hub 用: 枠の Claude の報告（返事の最後の文章）をチケットごとに残し、/na-progress で見る。

2026-12-09 ユーザー「作業が進むごとに共有スペースに保存。進捗を確認する na-コマンドも追加して hub の共有データを参照して出力するだけ」。
環境1〜6 はすぐ入れ替わるので、環境ではなくチケット番号ごとのファイルに残す（env を替えても続きが残る）。

  保存先  ~/.local/share/ticket-v2/hub/progress/<番号>.md（1チケット1ファイル・古いものは30件で捨てる）
  書く    hook（~/.claude/settings.json の Stop）: python3 -I hub_progress.py hook
          Claude が返事を終えるたびに、その返事の最後の文章を、枠のチケットのファイルに足す。
          同じ枠・同じ会話が続けて書いたときは、最新の1件に置き換える（ユーザーが「B」を選んだ）。
          チケットは枠の @ai_label（「#番号: 件名」。tmux-title が付ける）→ 無ければ ticket_v2・ticket_v2_api の feature/番号。
          ticket_v2 の環境（~/www/ticket_v2*）の外と、チケットが分からない枠（hub など）は何もしない。Codex は対象外（Stop hook が無い）
  見る    /na-progress                 固定の順（/na-order）で、各チケットの最新の報告の1行目
          /na-progress 15204           そのチケットの最近5件
          /na-progress 15204 all       残っている全件
          python3 hub_progress.py json 15204 [件数]   開発ダッシュボード用（JSON）
  手で書く python3 hub_progress.py add 15204 [--from 名前] < 本文   hub（MAIN）がまとめた報告を足す（--from の既定は main。
          同じ --from が続けて書いたときは最新の1件に置き換える）
"""
import fcntl
import json
import os
import re
import subprocess
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import slotname as sn  # noqa: E402  （枠の呼び名 [N]/[N-sub]。2026-12-13）

HUB = os.path.expanduser("~/.local/share/ticket-v2/hub")
DIR = os.environ.get("HUB_PROGRESS_DIR") or os.path.join(HUB, "progress")  # 環境変数は試験用
KEEP = 30           # 1チケットに残す件数
MAX_BODY = 4000     # 1件の本文の上限（字）
ENTRY = re.compile(r"^<!-- entry (.*?) -->$", re.M)
ENVS = {"ticket_v2": "env1", "ticket_v2_second": "env2", "ticket_v2_third": "env3",
        "ticket_v2_fourth": "env4", "ticket_v2_fifth": "env5", "ticket_v2_sixth": "env6"}


def _path(n):
    return os.path.join(DIR, f"{int(n)}.md")


def _parse(text):
    """ファイルの中身を [{meta…, "head", "body"}] にする（古い順）"""
    out = []
    marks = list(ENTRY.finditer(text))
    for k, m in enumerate(marks):
        meta = dict(kv.split("=", 1) for kv in m.group(1).split() if "=" in kv)
        chunk = text[m.end():marks[k + 1].start() if k + 1 < len(marks) else len(text)].strip("\n")
        head, _, body = chunk.partition("\n")
        out.append({**meta, "head": head.lstrip("# ").strip(), "body": body.strip()})
    return out


def _render(entries):
    parts = []
    for e in entries:
        meta = " ".join(f"{k}={e[k]}" for k in ("ts", "slot", "env", "session") if e.get(k))
        parts.append(f"<!-- entry {meta} -->\n## {e['head']}\n{e['body']}\n")
    return "\n".join(parts)


def load(n):
    try:
        with open(_path(n), encoding="utf-8") as f:
            return _parse(f.read())
    except FileNotFoundError:
        return []


def add(n, entry):
    """1件足す。最後の1件が同じ枠・同じ会話なら置き換える"""
    os.makedirs(DIR, exist_ok=True)
    p = _path(n)
    with open(p, "a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        entries = _parse(f.read())
        if entries and entries[-1].get("slot") == entry.get("slot") and entries[-1].get("session") == entry.get("session"):
            entries[-1] = entry
        else:
            entries.append(entry)
        f.seek(0)
        f.truncate()
        f.write(_render(entries[-KEEP:]))


# ---- hook（Stop） ----
def _tmux(*args):
    try:
        return subprocess.run(["tmux", *args], capture_output=True, text=True, timeout=3).stdout.strip()
    except Exception:
        return ""


def _tickets(pane, cwd):
    label = _tmux("show-options", "-p", "-v", "-t", pane, "@ai_label") if pane else ""
    m = re.match(r"^((?:[#＃]\d{4,6}\s*)+)", label)
    if m:
        return list(dict.fromkeys(re.findall(r"\d{4,6}", m.group(1))))
    nums = []
    for repo in ("ticket_v2_api", "ticket_v2"):
        try:
            b = subprocess.run(["git", "-C", os.path.join(cwd, repo), "branch", "--show-current"],
                               capture_output=True, text=True, timeout=3).stdout.strip()
        except Exception:
            b = ""
        mm = re.fullmatch(r"feature/(\d{4,6})", b)
        if mm:
            nums.append(mm.group(1))
    return list(dict.fromkeys(nums))


def _last_reply(transcript):
    """最後のユーザーの依頼のあとの、Claude の最後の文章と、使ったスキル"""
    rows = []
    try:
        with open(transcript, encoding="utf-8") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        return "", []
    text, skills = "", []
    for r in reversed(rows):
        msg = r.get("message") or {}
        c = msg.get("content")
        if r.get("type") == "user":
            # ツールの結果ではない、人（か hub）からの依頼まで戻ったら終わり
            if isinstance(c, str) or (isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "text" for b in c)
                                      and not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c)):
                if not r.get("isMeta"):
                    break
            continue
        if r.get("type") != "assistant" or not isinstance(c, list):
            continue
        for b in c:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use" and b.get("name") == "Skill":
                s = (b.get("input") or {}).get("skill")
                if s and s not in skills:
                    skills.insert(0, s)
        if not text:
            t = "\n".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text").strip()
            if t:
                text = t
    return text, skills


def hook():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    cwd = data.get("cwd") or os.getcwd()
    root = next((p for p in (cwd, os.path.dirname(cwd)) if os.path.basename(p) in ENVS
                 and os.path.dirname(p) == os.path.expanduser("~/www")), None)
    if not root:
        return  # ticket_v2 の環境の外（hub・ほかのプロジェクト）は残さない
    pane = os.environ.get("TMUX_PANE", "")
    nums = _tickets(pane, root)
    if not nums:
        return
    text = (data.get("last_assistant_message") or "").strip()
    text2, skills = _last_reply(data.get("transcript_path") or "")
    text = text or text2
    if not text:
        return
    title = _tmux("show-options", "-p", "-v", "-t", pane, "@cm_title") if pane else ""
    m = re.match(r"\[(\d+)\]\s*(env\d+)?\s*(\w+)?", title)
    slot = m.group(1) if m else ""
    env = (m.group(2) if m and m.group(2) else "") or ENVS[os.path.basename(root)]
    kind = "Codex" if m and m.group(3) and m.group(3).startswith("codex") else "Claude"
    if len(text) > MAX_BODY:
        text = text[:MAX_BODY] + "\n…（長いので切りました）"
    now = time.time()
    head = f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(now))} {(sn.label(slot) + ' ') if slot else ''}{env} {kind}{('・' + skills[-1]) if skills else ''}"
    entry = {"ts": str(int(now)), "slot": slot or "-", "env": env, "session": (data.get("session_id") or "")[:8],
             "head": head, "body": text}
    for n in nums:
        add(n, entry)


# ---- 見る ----
def _first_line(body):
    for line in body.splitlines():
        s = line.strip().lstrip("#>-* ").strip()
        if s:
            return s[:120]
    return ""


def _order():
    try:
        with open(os.path.join(HUB, "order.json"), encoding="utf-8") as f:
            return [str(x) for x in json.load(f).get("order", [])]
    except Exception:
        return []


def _cr():
    """watch.json から、チケットごとの修正依頼の回数（PR の合計）。2026-12-09"""
    try:
        with open(os.path.join(HUB, "watch.json"), encoding="utf-8") as f:
            items = json.load(f).get("items", [])
    except Exception:
        return {}
    return {str(i["id"]): sum(p.get("cr") or 0 for p in i.get("prs") or []) for i in items}


def run(args):
    if not args:
        order = _order()
        crs = _cr()
        have = {f[:-3] for f in os.listdir(DIR) if f.endswith(".md")} if os.path.isdir(DIR) else set()
        rows = []
        for k, n in enumerate(order, 1):
            es = load(n)
            rows.append(f"{k}. #{n} " + (f"修正依頼 {crs[n]}回・" if crs.get(n) else "") + (f"{es[-1]['head']}\n   {_first_line(es[-1]['body'])}" if es else "（報告なし）"))
        rest = sorted((n for n in have if n not in order), key=lambda n: -max((int(e.get("ts", 0)) for e in load(n)), default=0))
        for n in rest[:10]:
            es = load(n)
            rows.append(f"- #{n} {es[-1]['head']}\n   {_first_line(es[-1]['body'])}")
        return "進捗（固定の順。固定していないものは新しい順に10件）\n" + "\n".join(rows) if rows else "進捗の記録はまだありません"
    if not re.fullmatch(r"[#＃]?\d{4,6}", args[0]):
        return "⛔ 書き方: /na-progress（一覧）・/na-progress 番号 [all]"
    n = re.sub(r"\D", "", args[0])
    es = load(n)
    if not es:
        return f"#{n} の進捗の記録はありません"
    shown = es if args[1:2] == ["all"] else es[-5:]
    out = [f"#{n} の進捗（新しい順・{len(shown)}/{len(es)} 件）"]
    for e in reversed(shown):
        out.append(f"\n## {e['head']}\n{e['body']}")
    return "\n".join(out)


def main():
    a = sys.argv[1:]
    if a[:1] == ["hook"]:
        try:
            hook()
        except Exception:
            pass  # hook で Claude を止めない
        return
    if a[:1] == ["add"]:
        if len(a) < 2 or not re.fullmatch(r"[#＃]?\d{4,6}", a[1]):
            print("⛔ 書き方: hub_progress.py add 番号 [--from 名前] < 本文")
            sys.exit(2)
        n = re.sub(r"\D", "", a[1])
        who = a[a.index("--from") + 1] if "--from" in a[:-1] else "main"
        body = sys.stdin.read().strip()
        if not body:
            print("⛔ 本文が空です（標準入力で渡す）")
            sys.exit(2)
        now = time.time()
        add(n, {"ts": str(int(now)), "slot": who, "env": "hub", "session": who,
                "head": f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(now))} [{who}] hub のまとめ", "body": body[:MAX_BODY]})
        print(f"#{n} に足しました（{len(load(n))} 件）")
        return
    if a[:1] == ["json"]:
        n = re.sub(r"\D", "", a[1]) if len(a) > 1 else ""
        lim = int(a[2]) if len(a) > 2 else 5
        print(json.dumps({"id": n, "items": list(reversed(load(n)))[:lim] if n else []}, ensure_ascii=False))
        return
    print(run(a))


if __name__ == "__main__":
    main()
