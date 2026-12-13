---
name: na-boot
description: hub 専用。PC を立ち上げた後に monitor の [1]〜[6]・[1-sub]〜[6-sub] を起動し、枠のタイトルを前回のチケットに戻す（/na-boot・/na-boot title・/na-boot dry）
argument-hint: "[title|dry]（引数なしで起動＋タイトル）"
---

# na-boot（hub 専用）

`python3 ~/.local/share/ticket-v2/hub/bin/hub_boot.py $ARGUMENTS` を実行し、出力をそのまま返す。

- 引数なし: シェルのままの枠だけ monitor.txt のコマンドで起動 → 「Adding a new directory」が出たら Yes（自分の環境のフォルダだけ）→ タイトルを付ける
- `title`: 起動せずタイトルだけ付け直す／`dry`: 何をするかだけ出す
- 起動の前に ~/.claude.json へ各環境のルートと ticket_v2・ticket_v2_api の信頼済みの記録が無ければ足す（.bak-boot-<日時> を作る）
- タイトルは、Claude の枠（[N]）の環境の最新の会話から最後のチケット（hub からの依頼の #番号・ct-redmine／ct-branch／ct-resume・tmux-title ticket。/clear 後は無し）を判定し、相方の Codex の枠にも付ける。判定できない枠は付けない
- 実行後、hub は Codex の自動承認（codex_auto_yes.sh）をCodex の枠（[N-sub]）の新しいペインで起動し直す（スクラッチパッドが消えていれば会話記録から戻す）
