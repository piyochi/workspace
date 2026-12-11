#!/usr/bin/env python3
"""env_reset.py — 枠を /clear したときに、その環境の ticket_v2・ticket_v2_api を release に戻して git pull --rebase し、
workspace（ticket_v2_project のリポジトリ）に push 漏れがないかを確かめる。

使い方: env_reset.py <枠番号 1〜12>   （偶数は相方の Claude と同じ環境）
na_to.py が /clear を送れたあとに呼ぶ（2026-12-03 ユーザー「クリアしたときってブランチもreleaseにしてgit pull --rebaseして欲しい。
そんときにticket_v2_projectにpush漏れがあったら教えて欲しい」）。

- 未コミットの変更（追跡中のファイル）があるリポジトリは切り替えない（作業を消さないため）。そのまま報告する
- 離れる feature ブランチに push していないコミットがあれば報告する
- workspace は切り替えも pull もしない（release で操作する決まり。push は名指しのときだけ）。origin/release より先のコミット・未コミットを報告するだけ
"""
import os
import subprocess
import sys

ENV_DIRS = ["ticket_v2", "ticket_v2_second", "ticket_v2_third", "ticket_v2_fourth", "ticket_v2_fifth", "ticket_v2_sixth"]
REPOS = ["ticket_v2_api", "ticket_v2"]


def git(repo, *args, timeout=60):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def reset_repo(path, name):
    if not os.path.isdir(os.path.join(path, ".git")) and not os.path.isfile(os.path.join(path, ".git")):
        return f"{name}: リポジトリがありません"
    _, branch = git(path, "branch", "--show-current")
    _, dirty = git(path, "status", "--porcelain", "--untracked-files=no")
    if dirty:
        n = len(dirty.splitlines())
        return f"⚠️ {name}: 未コミットの変更が {n} ファイルあるので {branch or '(HEAD 分離)'} のままにしました"
    notes = []
    if branch and branch != "release":
        code, up = git(path, "rev-parse", "--abbrev-ref", f"{branch}@{{upstream}}")
        if code != 0:
            code2, cnt = git(path, "rev-list", "--count", f"origin/release..{branch}")
            if code2 == 0 and cnt != "0":
                notes.append(f"⚠️ {branch} は push 先が無く、release に無いコミットが {cnt} 件あります")
        else:
            git(path, "fetch", "--quiet", "origin", branch)
            _, ahead = git(path, "rev-list", "--count", f"{up}..{branch}")
            if ahead not in ("", "0"):
                notes.append(f"⚠️ {branch} に push していないコミットが {ahead} 件あります")
        code, out = git(path, "checkout", "release")
        if code != 0:
            return f"⚠️ {name}: release に切り替えられません（{out.splitlines()[-1] if out else ''}）"
    if not branch:
        code, out = git(path, "checkout", "release")
        if code != 0:
            return f"⚠️ {name}: HEAD 分離から release に切り替えられません（{out.splitlines()[-1] if out else ''}）"
    code, out = git(path, "pull", "--rebase", timeout=120)
    if code != 0:
        notes.append(f"⚠️ pull --rebase に失敗（{out.splitlines()[-1] if out else ''}）")
    _, head = git(path, "log", "--oneline", "-1")
    moved = f"{branch} → release" if branch and branch != "release" else "release"
    return f"{name}: {moved}・{head[:9]}" + ("（" + "／".join(notes) + "）" if notes else "")


def check_workspace(ws):
    git(ws, "fetch", "--quiet", "origin", "release")
    _, branch = git(ws, "branch", "--show-current")
    out = []
    if branch != "release":
        out.append(f"⚠️ ブランチが {branch or '(HEAD 分離)'} です（release で操作する決まり）")
    code, ahead = git(ws, "rev-list", "--count", "origin/release..release")
    if code == 0 and ahead != "0":
        _, log = git(ws, "log", "--oneline", "origin/release..release")
        out.append(f"⚠️ push していないコミットが {ahead} 件: " + " / ".join(l[:60] for l in log.splitlines()[:5]))
    _, dirty = git(ws, "status", "--porcelain", "--untracked-files=no")
    if dirty:
        files = [l[3:] for l in dirty.splitlines()]
        out.append(f"未コミットの変更 {len(files)} ファイル: " + "、".join(files[:4]) + (" ほか" if len(files) > 4 else ""))
    link = os.path.join(ws, "docs", "issues")
    if not os.path.islink(link):
        out.append("⚠️ docs/issues が ~/www/ticket_v2_docs へのリンクではありません")
    res = "workspace: " + ("／".join(out) if out else "push 漏れなし")
    docs = os.path.expanduser("~/www/ticket_v2_docs")  # issue docs・スキルの直しをコミットする共有用の clone（2026-12-12〜）
    if os.path.isdir(os.path.join(docs, ".git")):
        _, n = git(docs, "rev-list", "--count", "origin/release..release")
        _, d = git(docs, "status", "--porcelain")
        if (n and n != "0") or d:
            res += f"　ticket_v2_docs: 未push {n or 0}・未コミット {len(d.splitlines()) if d else 0}（/na-ws で確認）"
    return res


def main():
    if len(sys.argv) < 2 or not sys.argv[1].isdigit() or not 1 <= int(sys.argv[1]) <= 12:
        print("使い方: env_reset.py <枠番号 1〜12>")
        sys.exit(2)
    slot = int(sys.argv[1])
    ws = os.path.expanduser(f"~/www/{ENV_DIRS[(slot - 1) // 2]}")
    lines = [reset_repo(os.path.join(ws, r), r) for r in REPOS]
    lines.append(check_workspace(ws))
    print(f"環境{(slot - 1) // 2 + 1}: " + "　".join(lines))


if __name__ == "__main__":
    main()
