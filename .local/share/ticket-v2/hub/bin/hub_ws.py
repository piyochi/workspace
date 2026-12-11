#!/usr/bin/env python3
"""hub 用: 各環境の ticket_v2_project（~/www/ticket_v2*。issue docs・.claude/）の状態を見て、チケットの分だけ commit・push、pull --rebase する。`/na-ws` の実体。

2026-12-09 ユーザー「レビュー依頼したのに push し忘れたとかが増えてきて一元管理したい。チケットの分だけ push・変更入ってるけど最新を pull --rebase」。
workspace は常に release（個人の決まり）。push はこのコマンドを打ったこと自体を名指しの指示として扱う（force push はしない）。

  /na-ws                          全環境の状態（fetch してから。未 push・未コミット・遅れ・チケット別）
  /na-ws 15387                    そのチケットの、環境ごとの未 push のコミットと未コミットのファイル
  /na-ws push 15387 [env1]        （env を書かなければ docs）そのチケットの未 push のコミットだけを push（origin/release の上に一時 worktree で積み直して push →
                                  元の環境を pull --rebase --autostash して push 済みの分を消す）。別のチケットと混ざったコミットがあれば止める
  /na-ws commit 15387 [env1] [メッセージ]   そのチケットの未コミットのファイル（docs/issues/*/15387_*）だけをコミット（push はしない）
  /na-ws pull [env1|all]          release の環境を pull --rebase --autostash（既定は all。ぶつかったら元に戻して止める）
  force を付けると、その環境の Claude・Codex が処理中でも動かす（既定は処理中の環境は飛ばす）

単体でも動く: python3 hub_ws.py [引数…]。開発ダッシュボードは status_all(fetch=False) を使う。

2026-12-12 から: issue docs とスキルの直しは共有用の clone ~/www/ticket_v2_docs（env 名は docs）だけでコミット・push する。
環境1〜6の docs/issues は ticket_v2_docs/docs/issues へのシンボリックリンク（sparse-checkout で docs/issues を外し、
sparse.expectFilesOutsideOfPatterns=true・.git/info/exclude に /docs/issues）。docs から push したら環境1〜6を pull する。
環境の docs/issues がリンクでなくなっていたら一覧に ⚠ を出す。
"""
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
import tempfile

WWW = os.path.expanduser("~/www")
ENVS = [("env1", "ticket_v2"), ("env2", "ticket_v2_second"), ("env3", "ticket_v2_third"),
        ("env4", "ticket_v2_fourth"), ("env5", "ticket_v2_fifth"), ("env6", "ticket_v2_sixth"),
        ("docs", "ticket_v2_docs")]
DOCS_DIR = os.path.join(WWW, "ticket_v2_docs")
BRANCH = "release"
DOC = re.compile(r"^docs/issues/(?:active|archive)/(\d{4,6})_")
REFS = re.compile(r"#(\d{4,6})(?!\d)")
LEAD = re.compile(r"^\s*refs((?:\s*[#＃]\d{4,6}[,、]?)+)")  # 件名の先頭の「refs #番号 #番号」（本文に出てくる別の番号は数えない）


class Refuse(Exception):
    pass


def git(path, *args, timeout=60, check=False):
    r = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True, timeout=timeout)
    if check and r.returncode != 0:
        raise Refuse(f"git {' '.join(args[:3])} に失敗: {(r.stderr or r.stdout).strip()[:300]}")
    return r


def env_path(env):
    for e, d in ENVS:
        if env in (e, d):
            return e, os.path.join(WWW, d)
    raise Refuse(f"環境が分かりません: {env}（env1〜env6・docs）")


def file_ticket(path):
    m = DOC.match(path)
    return m.group(1) if m else ""


def busy_envs():
    """Claude・Codex が処理中の枠の環境（tmux の @ai_state=busy・@cm_title の envN）"""
    out = set()
    try:
        lines = subprocess.run(["tmux", "list-panes", "-a", "-F", "#{@cm_title}\t#{@ai_state}"],
                               capture_output=True, text=True, timeout=5).stdout.splitlines()
    except Exception:
        return out
    for line in lines:
        title, _, state = line.partition("\t")
        m = re.search(r"\benv(\d)\b", title)
        if m and state in ("busy", "sub"):
            out.add(f"env{m.group(1)}")
    return out


def status_env(env, path, fetch=False):
    """1環境の状態。commits: [{sha, subject, tickets, files}]・dirty: [{path, code, ticket}]"""
    st = {"env": env, "path": path, "ok": True}
    if not os.path.isdir(os.path.join(path, ".git")):
        return {**st, "ok": False, "error": "リポジトリがありません"}
    if fetch:
        git(path, "fetch", "-q", "origin", BRANCH, timeout=60)
    st["branch"] = git(path, "branch", "--show-current").stdout.strip()
    link = os.path.join(path, "docs", "issues")
    st["unlinked"] = env != "docs" and not (os.path.islink(link) and os.path.realpath(link) == os.path.realpath(os.path.join(DOCS_DIR, "docs", "issues")))
    st["rebasing"] = any(os.path.exists(os.path.join(path, ".git", d)) for d in ("rebase-merge", "rebase-apply"))
    lr = git(path, "rev-list", "--left-right", "--count", f"origin/{BRANCH}...HEAD").stdout.split()
    st["behind"], st["ahead"] = (int(lr[0]), int(lr[1])) if len(lr) == 2 else (0, 0)
    commits = []
    if st["ahead"]:
        # 中身がもう origin にあるコミット（/na-ws push で積み直して push した分）は数えない
        out = git(path, "log", "--reverse", "--cherry-pick", "--right-only", "--no-merges", "--name-only",
                  "--format=\x1e%H\x1f%s", f"origin/{BRANCH}...HEAD").stdout
        for chunk in out.split("\x1e")[1:]:
            head, _, rest = chunk.partition("\n")
            sha, _, subject = head.partition("\x1f")
            files = [f for f in rest.splitlines() if f.strip()]
            lead = LEAD.match(subject)
            tickets = set(REFS.findall(lead.group(1))) if lead else set()
            tickets |= {file_ticket(f) for f in files if file_ticket(f)}
            commits.append({"sha": sha, "subject": subject, "tickets": sorted(tickets), "files": files})
    st["commits"] = commits
    st["ahead"] = len(commits)
    dirty = []
    for line in git(path, "status", "--porcelain", "-uall").stdout.splitlines():
        code, p = line[:2], line[3:]
        p = p.split(" -> ")[-1].strip('"')
        dirty.append({"path": p, "code": code.strip(), "ticket": file_ticket(p)})
    st["dirty"] = dirty
    return st


def status_all(fetch=False):
    with concurrent.futures.ThreadPoolExecutor(len(ENVS)) as ex:
        return list(ex.map(lambda e: status_env(e[0], os.path.join(WWW, e[1]), fetch), ENVS))


def by_ticket(states):
    """チケット番号 → [{env, unpushed, dirty}]（開発ダッシュボード用）"""
    out = {}
    for s in states:
        if not s.get("ok"):
            continue
        per = {}
        for c in s["commits"]:
            for n in c["tickets"]:
                per.setdefault(n, {"env": s["env"], "unpushed": 0, "dirty": 0})["unpushed"] += 1
        for d in s["dirty"]:
            if d["ticket"]:
                per.setdefault(d["ticket"], {"env": s["env"], "unpushed": 0, "dirty": 0})["dirty"] += 1
        for n, v in per.items():
            out.setdefault(n, []).append(v)
    return out


# ---- 表示 ----
def _line(s, busy):
    if not s.get("ok"):
        return f"{s['env']}: ⛔ {s.get('error')}"
    flags = []
    if s["branch"] != BRANCH:
        flags.append(f"⚠ ブランチ {s['branch'] or '(detached)'}")
    if s["rebasing"]:
        flags.append("⚠ rebase の途中")
    if s.get("unlinked"):
        flags.append("⚠ docs/issues が ticket_v2_docs へのリンクではない")
    if s["ahead"]:
        flags.append(f"未push {s['ahead']}")
    if s["dirty"]:
        flags.append(f"未コミット {len(s['dirty'])}")
    if s["behind"]:
        flags.append(f"遅れ {s['behind']}")
    head = f"{s['env']}{'（処理中）' if s['env'] in busy else ''}: " + ("・".join(flags) if flags else "最新・変更なし")
    rows = [head]
    for c in s["commits"]:
        rows.append(f"   ↑ {c['sha'][:8]} {('#' + ' #'.join(c['tickets'])) if c['tickets'] else '(チケットなし)'} {c['subject'][:70]}")
    groups = {}
    for d in s["dirty"]:
        groups.setdefault(d["ticket"] or "-", []).append(d)
    for n, ds in groups.items():
        rows.append(f"   ✎ {('#' + n) if n != '-' else '(チケット外)'} {len(ds)} 件: " + ", ".join(os.path.basename(d['path']) for d in ds[:4]) + (" …" if len(ds) > 4 else ""))
    return "\n".join(rows)


def show_all():
    states, busy = status_all(fetch=True), busy_envs()
    return "ticket_v2_project（docs＝issue docs とスキルをコミットする共有用の clone・env1〜6＝各環境の workspace・fetch 済み）\n" + "\n".join(_line(s, busy) for s in states)


def show_ticket(n):
    states = status_all(fetch=True)
    rows = [f"#{n} の ticket_v2_project"]
    todo = []  # 環境ごとに次に打つコマンド（未コミットがあれば commit → push の順）
    for s in states:
        if not s.get("ok"):
            continue
        cs = [c for c in s["commits"] if n in c["tickets"]]
        ds = [d for d in s["dirty"] if d["ticket"] == n]
        if not cs and not ds:
            continue
        rows.append(f"{s['env']}（{s['branch']}・遅れ {s['behind']}）")
        for c in cs:
            mixed = [t for t in c["tickets"] if t != n]
            rows.append(f"   ↑ 未push {c['sha'][:8]} {c['subject'][:80]}" + (f"（⚠ #{' #'.join(mixed)} と混在）" if mixed else ""))
        for d in ds:
            rows.append(f"   ✎ 未コミット {d['code']} {d['path']}")
        if ds:
            todo.append(f"/na-ws commit {n} {s['env']}")
        todo.append(f"/na-ws push {n} {s['env']}")
    if len(rows) == 1:
        rows.append("どの環境にも未 push・未コミットはありません")
    else:
        rows.append("→ この順に打つ: " + " → ".join(todo))
    return "\n".join(rows)


# ---- 操作 ----
def _envs_for(n, env, states):
    if env:
        e, _ = env_path(env)
        return [s for s in states if s["env"] == e]
    return states


def _pull(s):
    path = s["path"]
    if s["branch"] != BRANCH:
        raise Refuse(f"{s['env']}: release ではありません（{s['branch']}）")
    if s["rebasing"]:
        raise Refuse(f"{s['env']}: rebase の途中です")
    r = git(path, "pull", "-q", "--rebase", "--autostash", "origin", BRANCH, timeout=120)
    if r.returncode != 0:
        git(path, "rebase", "--abort")
        err = next((l for l in (r.stderr or r.stdout).splitlines() if l.startswith(("error", "CONFLICT", "fatal"))), "").strip()
        raise Refuse(f"{s['env']}: pull --rebase がぶつかったので元に戻しました（{err[:160]}）")
    return f"{s['env']}: pull --rebase しました"


def do_pull(target, force):
    states, busy = status_all(fetch=True), busy_envs()
    targets = states if target in ("", "all") else _envs_for("", target, states)
    out = []
    for s in targets:
        if not s.get("ok"):
            continue
        if s["env"] in busy and not force:
            out.append(f"{s['env']}: 処理中なので飛ばしました（force で実行）")
            continue
        if not s["behind"]:
            out.append(f"{s['env']}: もう最新です")
            continue
        try:
            out.append(_pull(s))
        except Refuse as e:
            out.append(f"⛔ {e}")
    return "\n".join(out)


def do_commit(n, env, msg, force):
    states, busy = status_all(fetch=False), busy_envs()
    out = []
    for s in _envs_for(n, env, states):
        ds = [d for d in s.get("dirty", []) if d["ticket"] == n]
        if not ds:
            continue
        if s["branch"] != BRANCH:
            out.append(f"⛔ {s['env']}: release ではありません（{s['branch']}）")
            continue
        if s["env"] in busy and not force:
            out.append(f"{s['env']}: 処理中なので飛ばしました（force で実行）")
            continue
        staged = [l for l in git(s["path"], "diff", "--cached", "--name-only").stdout.splitlines() if l]
        others = [p for p in staged if file_ticket(p) != n]
        if others:
            out.append(f"⛔ {s['env']}: ほかのファイルがステージ済みなので止めました: {', '.join(others[:3])}")
            continue
        paths = [d["path"] for d in ds]
        git(s["path"], "add", "-A", "--", *paths, check=True)
        m = msg or f"refs #{n} issue docs 更新（{s['env']} の未コミット分 {len(paths)} 件）"
        git(s["path"], "commit", "-q", "-m", m, "--", *paths, check=True)
        out.append(f"{s['env']}: #{n} の {len(paths)} 件をコミットしました（push はまだ）")
    return "\n".join(out) or f"#{n} の未コミットはありません"


def do_push(n, env, force):
    states, busy = status_all(fetch=True), busy_envs()
    out = []
    for s in _envs_for(n, env, states):
        if not s.get("ok"):
            continue
        cs = [c for c in s["commits"] if n in c["tickets"]]
        if not cs:
            continue
        e, path = s["env"], s["path"]
        if s["branch"] != BRANCH or s["rebasing"]:
            out.append(f"⛔ {e}: release ではないか rebase の途中です")
            continue
        if s["env"] in busy and not force:
            out.append(f"{e}: 処理中なので飛ばしました（force で実行）")
            continue
        mixed = [c for c in cs if len(c["tickets"]) > 1]
        if mixed:
            out.append(f"⛔ {e}: ほかのチケットと混ざったコミットがあるので止めました: "
                       + ", ".join(f"{c['sha'][:8]}（#{' #'.join(c['tickets'])}）" for c in mixed))
            continue
        tmp = tempfile.mkdtemp(prefix=f"na-ws-{e}-")
        wt = os.path.join(tmp, "wt")
        try:
            git(path, "worktree", "add", "-q", "--detach", wt, f"origin/{BRANCH}", check=True)
            for c in cs:
                r = git(wt, "cherry-pick", c["sha"])
                if r.returncode != 0:
                    git(wt, "cherry-pick", "--abort")
                    raise Refuse(f"{e}: {c['sha'][:8]} を origin/release の上に積めませんでした（ぶつかり）。push していません")
            r = git(wt, "push", "-q", "origin", f"HEAD:{BRANCH}", timeout=120)
            if r.returncode != 0:
                raise Refuse(f"{e}: push に失敗しました: {(r.stderr or r.stdout).strip()[:300]}")
            out.append(f"{e}: #{n} のコミット {len(cs)} 件を push しました（" + ", ".join(c["sha"][:8] for c in cs) + "）")
        except Refuse as ex:
            out.append(f"⛔ {ex}")
            continue
        finally:
            git(path, "worktree", "remove", "--force", wt)
            shutil.rmtree(tmp, ignore_errors=True)
        try:
            out.append("   " + _pull({**s, "behind": 1}))  # push した分を元の環境から消す（同じ内容のコミットは rebase で落ちる）
        except Refuse as ex:
            out.append(f"   ⚠ {ex}（push は済み。あとで /na-ws pull {e}）")
        left = [d for d in s["dirty"] if d["ticket"] == n]
        if left:
            out.append(f"   ⚠ #{n} の未コミットが {len(left)} 件残っています（/na-ws commit {n} {e} の後にもう一度 push）")
        if e == "docs":  # 各環境の .claude/ などを最新にする（docs/issues はリンクなので元から同じ）
            out.append("   環境1〜6: " + do_pull("all", force).replace("\n", " / "))
    return "\n".join(out) or f"#{n} の未 push のコミットはありません"


USAGE = ("書き方: /na-ws（全環境）・/na-ws 番号・/na-ws push 番号 [env]・/na-ws commit 番号 [env] [メッセージ]・"
         "/na-ws pull [env|all]（force で処理中の環境も）")


def run(args):
    args = list(args)
    force = "force" in args
    args = [a for a in args if a != "force"]
    if not args:
        return show_all()
    sub = args[0]
    num = lambda a: re.sub(r"\D", "", a) if re.fullmatch(r"[#＃]?\d{4,6}", a or "") else ""
    envarg = lambda a: a if re.fullmatch(r"env[1-6]|docs", a or "") else ""
    if num(sub):
        return show_ticket(num(sub))
    if sub == "pull":
        return do_pull(args[1] if len(args) > 1 else "", force)
    if sub in ("push", "commit") and len(args) > 1 and num(args[1]):
        n = num(args[1])
        env = envarg(args[2]) if len(args) > 2 else ""
        if not env:  # 環境を書かなければ共有用の clone（2026-12-12 ユーザー「何も書かなかったら docs にしない？」）
            env = "docs"
        if sub == "push":
            return do_push(n, env, force)
        msg = " ".join(args[3:] if len(args) > 2 and envarg(args[2]) else args[2:]).strip()
        return do_commit(n, env, msg, force)
    raise Refuse(USAGE)


def main():
    try:
        print(run(sys.argv[1:]))
    except Refuse as e:
        print(f"⛔ {e}")


if __name__ == "__main__":
    main()
