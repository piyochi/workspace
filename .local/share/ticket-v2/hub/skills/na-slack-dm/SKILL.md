---
name: na-slack-dm
description: hub 専用。席を外す間の Slack DM 報告と、DM の返信の受け取り（2分ごとの監視）を on/off する（/na-slack-dm on・/na-slack-dm off・/na-slack-dm）
---

# na-slack-dm（hub 専用・Claude が実行する）

引数: `on` / `off` / なし（状態を見るだけ）。

## on
1. `python3 ~/.local/share/ticket-v2/hub/bin/hub_slack_dm.py on`
2. 返信の監視を Bash の run_in_background で1本だけ起動する: `bash ~/.local/share/ticket-v2/hub/bin/slack_reply_watch.sh`（既に動いていれば起動しない。`hub_slack_dm.py status` で確かめる）
3. `~/.claude/hooks/slack-dm.sh "<今動いている枠と答え待ちの一覧>" "hub"` で最初の DM を送る
4. on の間の決まり:
   - 枠が止まった・終わった・判断待ちになったら、画面の報告を読み、**内容を詳しく**（何をしたか・ハッシュ・URL・確かめの結果・判断してほしいことと推奨・返事の例）DM する。会話にも同じ要点を書く
   - 返信の監視が終わったら（SLACK_REPLY: の後が本文）、ユーザーの指示として扱い、受け取ったことを DM で返し、監視をもう1本起動し直す
   - 承認は書かれた範囲だけ（番号と操作）。曖昧なら DM で聞き返す
   - 判断待ちで止まった件は置いて、次のチケットを別の枠で進める（feedback_park_blocked_slot）

## off
1. `python3 ~/.local/share/ticket-v2/hub/bin/hub_slack_dm.py off`（返信の監視のプロセスも止める。ダッシュボードの「hub 監視」の DM も、この状態を見て止まる）
2. 会話の中で起動した監視のタスクがあれば TaskStop で止める
3. 以後は DM を送らず、報告は会話だけにする

## なし
`python3 ~/.local/share/ticket-v2/hub/bin/hub_slack_dm.py status` の結果をそのまま答える。

## 前提
- Slack アプリの Messages Tab で「メッセージの送信を許可」がオン（2026-12-10 に設定済み）
- DM の宛先・トークンは `~/.claude/hooks/slack-dm.sh` と同じ（1日1スレッド）
