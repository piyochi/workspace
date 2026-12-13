#!/usr/bin/env python3
"""hub 用: PC を立ち上げた後に monitor タブの [1]〜[12] を起動し、枠のタイトルを前回のチケットに戻す。`/na-boot` の実体。

2026-12-10 ユーザー「この作業PC立ち上げたら毎日やるからna-コマンド作って。[1]-[12]を起動させてタイトルも更新する作業を」。

  /na-boot              起動していない枠だけ起動 → タイトルを付ける
  /na-boot title        起動はせず、タイトルだけ付け直す
  /na-boot dry          何をするかだけ出す（送らない・書かない）

1. ~/.claude.json に、各環境のルートと ticket_v2・ticket_v2_api の「信頼済み」の記録が無ければ足す
   （無いと「Adding a new directory」の確認で止まる。環境5・6で毎回出ていた。足す前に .bak-boot-<日時> を作る）
2. 枠の起動コマンドは ~/.tmuxp/ticket_v2_project/monitor.txt（先頭の @ を外して送る）。シェルのままの枠だけに送る
3. それでも「Adding a new directory」が出た枠は「Yes, add it」を選ぶ（自分の環境のフォルダだけ）
4. タイトル: 奇数枠（Claude）の環境の最新の会話から最後のチケットを判定し（hub からの依頼の #番号・ct-redmine／ct-branch／ct-resume の番号・
   tmux-title ticket の番号。/clear 後は無し）、その枠と相方の Codex の枠に tmux-title ticket で付ける。判定できない枠は付けない
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import slotname as sn  # noqa: E402  （枠の呼び名 [N]/[N-sub]。2026-12-13）

HOME = os.path.expanduser("~")
MONITOR = os.path.join(HOME, ".tmuxp/ticket_v2_project/monitor.txt")
SESSION_WINDOW = "ticket_v2_project:monitor"
TITLE = os.path.join(HOME, "bin/tmux-title")
SUBS = ("ticket_v2", "ticket_v2_api")


def tmux(*a):
    return subprocess.run(["tmux", *a], capture_output=True, text=True, timeout=10).stdout


def slot_panes():
    """{枠番号: ペインID}（@cm_title の「[n] …」から）"""
    out = {}
    for p in tmux("list-panes", "-t", SESSION_WINDOW, "-F", "#{pane_id}").split():
        t = tmux("show-options", "-pqv", "-t", p, "@cm_title").strip()
        m = re.match(r"\[(\d+)\]", t)
        if m:
            out[int(m.group(1))] = p
    return out


def monitor_defs():
    """[(枠番号, フォルダ, コマンド)]（monitor.txt の順＝枠番号の順）"""
    defs = []
    for line in open(MONITOR, encoding="utf-8"):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = [x.strip() for x in line.split("|")]
        if len(parts) < 2:
            continue
        defs.append((len(defs) + 1, os.path.expanduser(parts[0]), parts[1].lstrip("@")))
    return defs


def ensure_trust(dirs, dry):
    p = os.path.join(HOME, ".claude.json")
    d = json.load(open(p))
    pr = d.setdefault("projects", {})
    miss = [x for x in dirs if not pr.get(x, {}).get("hasTrustDialogAccepted")]
    if not miss or dry:
        return miss
    shutil.copy(p, p + ".bak-boot-" + time.strftime("%Y%m%d%H%M%S"))
    for x in miss:
        pr.setdefault(x, {})["hasTrustDialogAccepted"] = True
    tmp = p + ".tmp-boot"
    with open(tmp, "w") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)
    return miss


def text_of(c):
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return " ".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    return ""


def last_ticket(envdir):
    pd = os.path.join(HOME, ".claude/projects", envdir.replace("/", "-").replace("_", "-"))
    fs = sorted(glob.glob(pd + "/*.jsonl"), key=os.path.getmtime)
    if not fs:
        return None
    t = None
    for line in open(fs[-1], errors="ignore"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        c = o.get("message", {}).get("content")
        if o.get("type") == "user":
            s = re.sub(r"^\s*<pasted_content[^>]*>\s*", "", text_of(c)).strip()
            if "<command-name>/clear</command-name>" in s:
                t = None
            if s.startswith("hub から"):
                m = re.search(r"#(\d{5})", s)
                t = m.group(1) if m else t
            m = re.match(r"/?ct-(?:redmine|branch|resume)\s+(\d{5})", s) or re.search(
                r"<command-name>/ct-(?:redmine|branch|resume)</command-name>.*?<command-args>\s*(\d{5})", s, re.S)
            if m:
                t = m.group(1)
        elif o.get("type") == "assistant" and isinstance(c, list):
            for b in c:
                if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Bash":
                    m = re.search(r"tmux-title\S*\s+ticket\s+(\d{5})", b.get("input", {}).get("command", ""))
                    if m:
                        t = m.group(1)
    return t


def is_shell(p):
    """シェルが何も動かしていない（子プロセスが無い）枠。bin/claude・bin/codex は bash のラッパーなので名前では見分けない"""
    pid = tmux("display-message", "-p", "-t", p, "#{pane_pid}").strip()
    r = subprocess.run(["pgrep", "-P", pid], capture_output=True, text=True)
    return pid.isdigit() and not r.stdout.strip()


def main(argv):
    mode = argv[0] if argv else "boot"
    dry = mode == "dry"
    panes = slot_panes()
    defs = monitor_defs()
    envs = sorted({d for _, d, _ in defs})

    trust = [e for e in envs] + [os.path.join(e, s) for e in envs for s in SUBS]
    miss = ensure_trust(trust, dry)
    if miss:
        print(("（dry）足す予定" if dry else "信頼済みの記録を足しました") + ": " + "・".join(m.replace(HOME, "~") for m in miss))

    started = []
    if mode != "title":
        for n, d, cmd in defs:
            p = panes.get(n)
            if not p:
                print(f"⚠️ {sn.label(n)} の枠が見つかりません")
                continue
            if not is_shell(p):
                continue
            if not dry:
                tmux("send-keys", "-t", p, "C-u")
                tmux("send-keys", "-t", p, "-l", f"cd {d} && {cmd}")
                tmux("send-keys", "-t", p, "Enter")
            started.append(n)
        print(("（dry）起動する枠: " if dry else "起動した枠: ") + (" ".join(sn.label(n) for n in started) or "なし（全部起動済み）"))

    if started and not dry:
        # 「Adding a new directory」の確認が出たら Yes（自分の環境のフォルダだけ）。最大60秒
        pend = set(started)
        for _ in range(12):
            time.sleep(5)
            for n in list(pend):
                s = tmux("capture-pane", "-p", "-J", "-t", panes[n])
                if "Adding a new directory" in s and "Yes, add it" in s:
                    m = re.search(r"Adding a new directory:\s*\n\s*(\S+)", s)
                    if m and any(m.group(1).startswith(e + "/") for e in envs):
                        tmux("send-keys", "-t", panes[n], "Down", "Enter")
                        print(f"{sn.label(n)} 追加の確認に Yes: {m.group(1).replace(HOME, '~')}")
                        continue
                if "❯" in s or "Ask Codex" in s or "›" in s:
                    pend.discard(n)
            if not pend:
                break
        for n in sorted(pend):
            print(f"⚠️ {sn.label(n)} がまだ入力待ちになっていません（画面を見てください）")

    for n, d, _ in defs:
        if n % 2 == 0:
            continue
        t = last_ticket(d)
        pair = [x for x in (n, n + 1) if x in panes]
        if not t:
            print(f"{sn.label(n)}{sn.label(n + 1)} {os.path.basename(d)}: チケットを判定できないのでタイトルは付けません")
            continue
        if dry:
            print(f"（dry）{sn.label(n)}{sn.label(n + 1)} → #{t}")
            continue
        for x in pair:
            r = subprocess.run([TITLE, "--pane", panes[x], "ticket", t], capture_output=True, text=True, timeout=30)
            if r.returncode != 0:
                print(f"⚠️ {sn.label(x)} タイトル失敗: {(r.stderr or r.stdout).strip()[:120]}")
        print(f"{sn.label(n)}{sn.label(n + 1)} → #{t}")


if __name__ == "__main__":
    main(sys.argv[1:])
