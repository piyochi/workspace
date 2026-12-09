---
name: na-progress
description: 枠の Claude の報告（返事の最後の文章）をチケットごとに見る（固定の順で最新の1行・番号で最近5件・all で全件）。処理は hub の UserPromptSubmit hook が行う
argument-hint: "[番号 [all]]（引数なしで固定の順の一覧）"
disable-model-invocation: true
---

# na-progress（hub 専用）

このスキルは「/」の候補に `/na-progress` を出すためだけにある。処理は hub の UserPromptSubmit hook
（`~/.local/share/ticket-v2/hub/bin/na_to.py --hook`）が行い、プロンプトを止めるので、通常はこの本文が読まれることはない。

記録は `~/.local/share/ticket-v2/hub/progress/<番号>.md`。各環境の Claude が返事を終えるたびに、個人の
`~/.claude/settings.json` の Stop hook（`hub_progress.py hook`）が、枠のチケット（@ai_label の「#番号」→ 無ければ feature/番号）
のファイルに足す。同じ枠・同じ会話が続けて書いたときは最新の1件に置き換え、1チケット30件まで残す。Codex は対象外。

| 書き方 | すること |
|---|---|
| `/na-progress` | 固定の順（/na-order）で、各チケットの最新の報告の1行目（固定していないものは新しい順に10件） |
| `/na-progress 15204` | そのチケットの最近5件（新しい順） |
| `/na-progress 15204 all` | 残っている全件 |

この本文が読まれた＝hook が動いていない。`python3 ~/.local/share/ticket-v2/hub/bin/hub_progress.py $ARGUMENTS` を実行し、
出力をそのまま返して終える。
