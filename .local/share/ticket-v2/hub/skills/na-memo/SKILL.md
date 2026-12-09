---
name: na-memo
description: 開発ダッシュボードの「メモ」欄を見る・足す・消す（見出し一覧・#番号や見出しのまとまりの表示・1行追加・行の削除・見出しごと削除）。処理は hub の UserPromptSubmit hook が行う
argument-hint: "[#番号|見出し:] [本文]（引数なしで見出し一覧）・del #番号|見出し: 文字・drop #番号|見出し:"
disable-model-invocation: true
---

# na-memo（hub 専用）

このスキルは「/」の候補に `/na-memo` を出すためだけにある。処理は hub の `.claude/settings.local.json` の
UserPromptSubmit hook（`~/.local/share/ticket-v2/hub/bin/na_to.py --hook`）が行い、プロンプトを止めるので、
通常はこの本文が読まれることはない。メモは開発ダッシュボードの /api/memo（`~/.local/share/dev-dashboard/memo.json`）。

| 書き方 | すること |
|---|---|
| `/na-memo` | 見出しの一覧（まとまりの行数つき） |
| `/na-memo #15306` | #15306 の見出しのまとまりを表示 |
| `/na-memo #15306 本文` | #15306 のまとまりの末尾に1行足す（無ければ「#15306: 件名 -----」をチケットの見出しの一番上に作る） |
| `/na-memo 見出し: 本文` | その見出しに1行足す（無ければいちばん下に作る）。`見出し:` だけなら表示 |
| `/na-memo 本文` | 先頭の見出しに1行足す |
| `/na-memo del #15306 文字` | そのまとまりで「文字」を含む行を消す（1行に決まるときだけ） |
| `/na-memo drop #15306` | 見出しごと消す（消した中身を画面に出す） |

この本文が読まれた＝hook が動いていない。`python3 ~/.local/share/ticket-v2/hub/bin/hub_memo.py $ARGUMENTS` を実行し、
出力をそのまま返して終える。
