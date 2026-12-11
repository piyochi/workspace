---
name: na-ws
description: 各環境の ticket_v2_project（issue docs・.claude/）の状態を一元管理する（未 push・未コミット・遅れをチケット別に表示・チケットの分だけ commit/push・pull --rebase）。処理は hub の UserPromptSubmit hook が行う
argument-hint: "[番号]・commit 番号 [env] [メッセージ]・push 番号 [env]・pull [env|all]（force で処理中の環境も）"
disable-model-invocation: true
---

# na-ws（hub 専用）

このスキルは「/」の候補に `/na-ws` を出すためだけにある。処理は hub の UserPromptSubmit hook
（`~/.local/share/ticket-v2/hub/bin/na_to.py --hook`）が行い、プロンプトを止めるので、通常はこの本文が読まれることはない。
対象は `~/www/ticket_v2`・`ticket_v2_second`〜`ticket_v2_sixth`（env1〜6）と、issue docs・スキルをコミットする共有用の clone `~/www/ticket_v2_docs`（env 名 `docs`）の release。本体は `hub/bin/hub_ws.py`。
2026-12-12 から環境1〜6の `docs/issues` は `ticket_v2_docs/docs/issues` へのリンク。issue docs のコミット・push は `docs` で行う。push・commit で環境を書かなければ `docs` になる（`/na-ws push 15387`）、push の後に環境1〜6を自動で pull する。環境の `docs/issues` がリンクでなくなっていたら一覧に ⚠ を出す。

| 書き方 | すること |
|---|---|
| `/na-ws` | 全環境を fetch して、未 push のコミット・未コミットのファイル・遅れをチケット別に表示 |
| `/na-ws 15387` | そのチケットの分だけ、環境ごとに表示 |
| `/na-ws push 15387 [env1]` | そのチケットの未 push のコミットだけを push（origin/release の上に一時 worktree で積み直して push → 元の環境を pull --rebase --autostash）。ほかのチケットと混ざったコミット・ぶつかりがあれば止める。force push はしない |
| `/na-ws commit 15387 [env1] [メッセージ]` | そのチケットの未コミットのファイル（docs/issues/*/15387_*）だけをコミット（push はしない） |
| `/na-ws pull [env1\|all]` | release の環境を pull --rebase --autostash。ぶつかったら元に戻して止める |

- チケットの判定は、コミットの件名の先頭の `refs #番号` と、触ったファイルの `docs/issues/*/<番号>_*` だけ（件名の本文に出てくる別の番号は数えない）
- その環境の Claude・Codex が処理中（tmux の @ai_state=busy）なら飛ばす。`force` を付けると動かす
- push はこのコマンドを打ったこと自体を名指しの指示として扱う（個人の決まり「workspace の push は名指しの指示のときだけ」の範囲内）

この本文が読まれた＝hook が動いていない。`python3 ~/.local/share/ticket-v2/hub/bin/hub_ws.py $ARGUMENTS` を実行し、
出力をそのまま返して終える。
