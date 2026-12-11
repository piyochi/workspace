#!/usr/bin/env python3
"""hub 用: 開発ダッシュボードの「メモ」欄を見る・足す・消す。`/na-memo` の実体。

メモは「見出し -----」（後ろに - を3つ以上）の行で区切ったまとまりの並び。チケットの見出しは「#番号: 件名 -----」。
読み書きはダッシュボードの /api/memo を通す（開いている画面と書き込みがぶつかったら、読み直して1回だけやり直す）。

  /na-memo                       見出しの一覧（まとまりの行数つき）
  /na-memo #15306                #15306 の見出しのまとまりを表示
  /na-memo #15306 本文           #15306 のまとまりの末尾に1行足す（見出しが無ければ「#15306: 件名 -----」をチケットの見出しの一番上に作る）
  /na-memo 見出し: 本文          その見出しのまとまりの末尾に1行足す（無ければ見出しをいちばん下に作る）。「見出し:」だけなら表示
  /na-memo 本文                  先頭の見出しのまとまりの末尾に1行足す
  /na-memo del #15306 文字       そのまとまりで「文字」を含む行を消す（1行に決まるときだけ）
  /na-memo drop #15306           見出しごとまとまりを消す（消した中身は画面に出すので、戻すときはそれを使う）
  /na-memo ai #15306 本文        AI の処理の記録。そのチケットの「🤖 」で始まる1行を置き換える（無ければ状態・ブランチ・URL の行の後ろに作る。追記しない）

単体でも動く: python3 hub_memo.py [引数…]
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

DASH_DIR = os.path.expanduser("~/.local/share/dev-dashboard")
DASH_BASE = "http://127.0.0.1:8765"
HEAD = re.compile(r"^(.*?)\s*-{3,}\s*$")       # 見出しの行（後ろに - を3つ以上）
TICKET = re.compile(r"^[#＃](\d{4,6})$")        # 引数の「#番号」
HEAD_TICKET = re.compile(r"[#＃](\d{4,6})(?!\d)")
AI_MARK = "🤖 "                                  # AI の処理の記録の行（チケットごとに1行・/na-memo ai で置き換える）
USAGE = ("書き方: /na-memo（一覧）・/na-memo #番号 [本文]・/na-memo 見出し: [本文]・/na-memo 本文（先頭の見出しに足す）"
         "・/na-memo del #番号|見出し: 文字・/na-memo drop #番号|見出し:・/na-memo ai #番号 本文（AI の記録の1行を置き換え）")


class Refuse(Exception):
    pass


def _req(path, body=None):
    with open(os.path.join(DASH_DIR, "config.json"), encoding="utf-8") as f:
        key = json.load(f).get("key", "")
    headers = {"Cookie": f"dd_key={key}"}
    data = None
    if body is not None:
        headers.update({"Content-Type": "application/json", "X-Dashboard": "1"})
        data = json.dumps(body, ensure_ascii=False).encode()
    req = urllib.request.Request(DASH_BASE + path, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r), r.status
    except urllib.error.HTTPError as e:
        return json.load(e), e.code


def load():
    d, _ = _req("/api/memo")
    return d["text"], d["updated"]


def save(change):
    """change(text) -> 新しい text。書き込みがぶつかったら（409）読み直して1回だけやり直す。"""
    for _ in range(2):
        text, updated = load()
        new = change(text)
        d, code = _req("/api/memo", {"text": new, "base": updated})
        if code == 200:
            return
        if code != 409:
            raise Refuse(d.get("error") or f"保存できませんでした（{code}）")
    raise Refuse("別の画面でメモが続けて更新されています。少し待ってからやり直してください")


def sections(lines):
    """[(見出しの名前, 見出しの行番号, まとまりの終わりの行番号（含まない）)]。最初の見出しより前の行は数えない。"""
    heads = [(i, HEAD.match(l).group(1).strip()) for i, l in enumerate(lines) if HEAD.match(l) and HEAD.match(l).group(1).strip()]
    return [(name, i, heads[k + 1][0] if k + 1 < len(heads) else len(lines)) for k, (i, name) in enumerate(heads)]


def label(key):
    return f"#{key[1]}" if key[0] == "ticket" else key[1]


def find(lines, key):
    """key は ("ticket", 番号) か ("name", 見出し)。見つからなければ None。見出しは完全一致 → 1つだけ含むもの の順。"""
    secs = sections(lines)
    if key[0] == "ticket":
        hits = [s for s in secs if key[1] in HEAD_TICKET.findall(s[0])[:1]]  # 見出しの最初の #番号 で決める
        return hits[0] if hits else None
    want = key[1].strip()
    exact = [s for s in secs if s[0] == want]
    if exact:
        return exact[0]
    part = [s for s in secs if want in s[0]]
    if len(part) > 1:
        raise Refuse(f"「{want}」を含む見出しが {len(part)} 個あります: " + "・".join(s[0] for s in part[:6]))
    return part[0] if part else None


def body_end(lines, sec):
    """まとまりの最後の空でない行の次（足す位置）。まとまりの後ろの空行は残す。"""
    end = sec[2]
    while end > sec[1] + 1 and not lines[end - 1].strip():
        end -= 1
    return end


def show(lines, sec):
    body = lines[sec[1] + 1:sec[2]]
    while body and not body[-1].strip():
        body.pop()
    return f"▼ {sec[0]}（{len(body)} 行）\n" + ("\n".join(body) if body else "（中身なし）")


def subject_of(n):
    try:
        d, code = _req(f"/api/redmine/issue?ticket={n}")
        return d.get("subject", "") if code == 200 else ""
    except (OSError, ValueError):
        return ""


def parse_target(args):
    """引数の先頭から対象（#番号 か「見出し:」）を取る。(key, 残りの文字) を返す。対象が無ければ (None, 全部)。"""
    text = " ".join(args).strip()
    if args and TICKET.match(args[0]):
        return ("ticket", TICKET.match(args[0]).group(1)), " ".join(args[1:]).strip()
    m = re.match(r"^([^:：/]{1,40}?)\s*[:：](?!//)\s*(.*)$", text)  # 「見出し: 本文」（https:// などは見出しにしない）
    if m:
        return ("name", m.group(1)), m.group(2).strip()
    return None, text


def run(args):
    if not args:
        text, _ = load()
        secs = sections(text.split("\n"))
        if not secs:
            return "（メモに見出しがありません）"
        lines = text.split("\n")
        return f"メモの見出し {len(secs)} 個\n" + "\n".join(
            f"- {name}（{sum(1 for l in lines[a + 1:b] if l.strip())} 行）" for name, a, b in secs)

    if args[0] == "ai":
        # AI（hub・枠の Claude）が処理の記録を残す行。チケットごとに「🤖 」で始まる1行だけを持ち、毎回置き換える（追記しない）。
        # 人が書いた行には触らない。2026-12-09 ユーザー「更新じゃなくて追記されてる。毎回更新するようにして」
        key, rest = parse_target(args[1:])
        if not key or key[0] != "ticket" or not rest:
            raise Refuse("書き方: /na-memo ai #番号 本文（そのチケットの 🤖 の行を置き換える）")
        import datetime
        line = f"{AI_MARK}{datetime.datetime.now():%m/%d %H:%M} {rest}"
        subject = subject_of(key[1])
        out = {}

        def change(text):
            lines = text.split("\n") if text else []
            sec = find(lines, key)
            if not sec:
                secs = sections(lines)
                head = f"#{key[1]}: {subject} -----" if subject else f"#{key[1]} -----"
                first_ticket = next((s for s in secs if HEAD_TICKET.match(s[0])), None)
                at = first_ticket[1] if first_ticket else len(lines)
                out["msg"] = f"見出し「{head}」を作って 🤖 の行を書きました"
                return "\n".join(lines[:at] + [head, line] + lines[at:])
            mine = [i for i in range(sec[1] + 1, sec[2]) if lines[i].startswith(AI_MARK)]
            if mine:
                new = list(lines)
                new[mine[0]] = line
                for i in reversed(mine[1:]):  # 2行以上あれば1行にまとめる
                    del new[i]
                out["msg"] = f"「{sec[0]}」の 🤖 の行を置き換えました"
                return "\n".join(new)
            # 無ければ、見出しの直後の「状態・ブランチ・URL」の並びの後ろに入れる
            at = sec[1] + 1
            while at < sec[2] and re.match(r"^(環境|ブランチ|https?://|本番|env)", lines[at].strip()):
                at += 1
            out["msg"] = f"「{sec[0]}」に 🤖 の行を書きました"
            return "\n".join(lines[:at] + [line] + lines[at:])
        save(change)
        return out["msg"] + f": {line}"

    if args[0] in ("del", "drop"):
        op = args[0]
        key, rest = parse_target(args[1:])
        if not key:
            raise Refuse(USAGE)
        if op == "del" and not rest:
            raise Refuse("消す行に含まれる文字を書いてください（例: /na-memo del #15306 レビュー待ち）")
        out = {}

        def change(text):
            lines = text.split("\n")
            sec = find(lines, key)
            if not sec:
                raise Refuse(f"見出し「{label(key)}」がメモにありません")
            if op == "drop":
                out["msg"] = f"見出しごと消しました。消した中身:\n" + "\n".join(lines[sec[1]:body_end(lines, sec)])
                return "\n".join(lines[:sec[1]] + lines[sec[2]:])
            hits = [i for i in range(sec[1] + 1, sec[2]) if rest in lines[i]]
            if not hits:
                raise Refuse(f"「{sec[0]}」に「{rest}」を含む行はありません")
            if len(hits) > 1:
                raise Refuse(f"「{rest}」を含む行が {len(hits)} 行あります。もっと絞ってください:\n" + "\n".join(f"  {lines[i]}" for i in hits[:10]))
            out["msg"] = f"「{sec[0]}」から消しました: {lines[hits[0]]}"
            return "\n".join(lines[:hits[0]] + lines[hits[0] + 1:])
        save(change)
        return out["msg"]

    key, rest = parse_target(args)
    if key and not rest:  # 表示だけ
        text, _ = load()
        lines = text.split("\n")
        sec = find(lines, key)
        if not sec:
            raise Refuse(f"見出し「{label(key)}」がメモにありません（足すときは本文も書いてください）")
        return show(lines, sec)
    if not rest:
        raise Refuse(USAGE)
    subject = subject_of(key[1]) if key and key[0] == "ticket" else ""
    out = {}

    def change(text):
        lines = text.split("\n") if text else []
        secs = sections(lines)
        sec = find(lines, key) if key else (secs[0] if secs else None)
        if sec:
            at = body_end(lines, sec)
            out["msg"] = f"「{sec[0]}」に足しました: {rest}"
            return "\n".join(lines[:at] + [rest] + lines[at:])
        if key and key[0] == "ticket":
            head = f"#{key[1]}: {subject} -----" if subject else f"#{key[1]} -----"
            first_ticket = next((s for s in secs if HEAD_TICKET.match(s[0])), None)  # チケットの見出しの一番上（ダッシュボードの ✎ と同じ位置）
            at = first_ticket[1] if first_ticket else len(lines)
            out["msg"] = f"見出し「{head}」を作って足しました: {rest}"
            return "\n".join(lines[:at] + [head, rest] + lines[at:])
        name = key[1] if key else "memo"
        out["msg"] = f"見出し「{name} -----」をいちばん下に作って足しました: {rest}"
        tail = lines[:]
        while tail and not tail[-1].strip():
            tail.pop()
        return "\n".join(tail + [f"{name} -----", rest])
    save(change)
    return out["msg"]


def main():
    try:
        print(run(sys.argv[1:]))
    except Refuse as e:
        print(f"⛔ {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
