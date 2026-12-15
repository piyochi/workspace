#!/usr/bin/env python3
"""社内資料（na-shanai）のタイトルの台帳。開発ダッシュボードの吹き出しの「社内資料」の行が読む。

台帳: ~/.local/share/ticket-v2/shanai_titles.json（{"<人>/<名前>": "<title>"}）
  set <人>/<名前> <index.html>  … 上げた HTML の <title> を台帳に書く（na-shanai の手順4の後に呼ぶ）
  sync                          … サーバーの ct-artifacts/*/*/index.html の <title> をまとめて取り直す
                                  （ssh。環境変数 CORICH_DESIGIN_PASSWORD が要る。値は表示しない）
2026-12-14 ユーザー「社内資料だけ『社内資料 12938 英語』みたいになってる。ちゃんとタイトルを書いて欲しい」
"""
import html
import json
import os
import re
import subprocess
import sys

BOOK = os.path.expanduser("~/.local/share/ticket-v2/shanai_titles.json")
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


def load():
    try:
        with open(BOOK, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(d):
    tmp = BOOK + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, BOOK)


def clean(t):
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "set":
        key, path = sys.argv[2], sys.argv[3]
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", key):
            sys.exit("キーは <人>/<名前>")
        m = TITLE.search(open(path, encoding="utf-8", errors="replace").read())
        if not m:
            sys.exit(f"{path} に <title> がない")
        d = load()
        d[key] = clean(m.group(1))
        save(d)
        print(f"{key}: {d[key]}")
    elif len(sys.argv) == 2 and sys.argv[1] == "sync":
        cmd = ("cd ~/htdocs/stage_ticket/ct-artifacts && for f in */*/index.html; do "
               "printf '%s\\t' \"${f%/index.html}\"; grep -o -i -m1 '<title[^>]*>[^<]*' \"$f\" | sed 's/<[^>]*>//'; echo; done")
        out = subprocess.run(["sshpass", "-e", "ssh", "-o", "RemoteCommand=none", "-o", "RequestTTY=no", "corich-design", cmd],
                             env={**os.environ, "SSHPASS": os.environ.get("CORICH_DESIGIN_PASSWORD", "")},
                             capture_output=True, text=True, timeout=60)
        if out.returncode != 0:
            sys.exit("ssh に失敗: " + out.stderr.strip().splitlines()[-1] if out.stderr.strip() else "ssh に失敗")
        d = load()
        for line in out.stdout.splitlines():
            if "\t" in line:
                k, t = line.split("\t", 1)
                if t.strip():
                    d[k] = clean(t)
        save(d)
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
