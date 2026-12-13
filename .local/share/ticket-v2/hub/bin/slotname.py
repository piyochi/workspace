"""monitor の枠の呼び名（2026-12-13〜）。

tmux の中の名前（@cm_title）は旧番号の [1]〜[12] のまま（ct-link・ct-pr-turn などチームのスキルが \\[(\\d+)\\] で枠を引くため）。
人に見せる・人から受け取るのは新しい呼び名だけ: 環境N の Claude = [N]、環境N の Codex = [N-sub]。
  旧 [2N-1] ⇔ 新 [N]、旧 [2N] ⇔ 新 [N-sub]
hub のスクリプトは中では旧番号で扱い、入口で parse()、出口で label() を通す。
"""
import re

_RE = re.compile(r"^\[?\s*([1-6])\s*(?:-?\s*(sub|s|codex))?\s*\]?$", re.I)


def parse(s):
    """'3'・'[3]'・'3-sub'・'[3-sub]' → 旧番号（3 → 5、3-sub → 6）。合わなければ None"""
    m = _RE.match(str(s).strip())
    if not m:
        return None
    n = int(m.group(1))
    return 2 * n if m.group(2) else 2 * n - 1


def name(old):
    """旧番号 → '3' / '3-sub'"""
    old = int(old)
    return f"{(old + 1) // 2}-sub" if old % 2 == 0 else str((old + 1) // 2)


def label(old):
    """旧番号 → '[3]' / '[3-sub]'"""
    return f"[{name(old)}]"


def label_title(title):
    """'[5] env3 …' の先頭の旧番号を新しい呼び名に置き換える（画面に出す文字用）"""
    return re.sub(r"^\[(\d+)\]", lambda m: label(m.group(1)) if 1 <= int(m.group(1)) <= 12 else m.group(0), title or "")


USAGE = "枠は [1]〜[6]（Claude）・[1-sub]〜[6-sub]（Codex）"


_SLOT_TOKEN = re.compile(r"^\[?[1-6]\s*-?\s*(sub|s|codex)\]?$", re.I)


def is_token(a):
    """引数の1語が枠の呼び名か（'3'・'[3]'・'3-sub'）。チケット番号（4桁以上）とは桁数で分ける"""
    a = str(a).strip()
    return bool(re.fullmatch(r"\[?[1-6]\]?", a) or _SLOT_TOKEN.match(a))


def relabel_text(text):
    """開発ダッシュボードなど旧番号で書かれた文の中の [n]（1〜12）を新しい呼び名にする。1回だけ通すこと"""
    return re.sub(r"\[(\d{1,2})\]", lambda m: label(m.group(1)) if 1 <= int(m.group(1)) <= 12 else m.group(0), text or "")
