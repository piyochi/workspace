# グローバル設定

## Slack DM送信

「slackにDMして」「SlackでDMして」「DMして」などのフレーズがあった場合、自分にSlack DMを送信する。

### 送信方法（1日1スレッドで整理）

共通スクリプトを使用して、1日1スレッドにまとめて送信する：

```bash
~/.claude/hooks/slack-dm.sh "メッセージ" "セッション名（任意）"
```

**特徴：**
- 1日の最初のメッセージがスレッドの親になる
- 以降のメッセージは同じスレッドに返信として追加
- 各メッセージにタイムスタンプが付く
- セッション名を指定すると識別しやすくなる

### 使用例

- `/planner 計画を立てて終わったらslackにDMして` → 計画完了後に結果をDM
- `作業完了したらDMして` → 作業完了報告をDM

### 送信手順

1. Bashツールで共通スクリプトを実行：
   ```bash
   ~/.claude/hooks/slack-dm.sh "✅ タスク完了しました" ""
   ```

2. または、詳細なメッセージの場合：
   ```bash
   ~/.claude/hooks/slack-dm.sh "📋 作業完了報告\n- RuboCop修正完了\n- テスト全件パス" ""
   ```

## Codex に依頼するとき

tmux の枠の Codex に仕事を送るときは、どのプロジェクトでも次のとおりにする（連動先に送るときは `ct-link` スキル）。

- 送るのは `python3 ~/.local/share/ticket-v2/bin/codex_send.py [--new] --kind <種類> <%ペインID> <依頼文ファイル>`。`tmux send-keys` で直接打たない
- **モデルは依頼の種類で毎回自動で選ぶ**（ユーザーに聞かない）: `light`（小さな直し）/ `impl`（普通の実装。迷ったらこれ）/ `deep`（設計に関わる実装・難しい調査）/ `hardest`（deep で2回失敗）。一覧は `python3 ~/.claude/scripts/codex_model.py kinds`。切り替わるのは今の会話だけで、既定の設定は変えない
- **`--new`（新しい会話）は区切りのときだけ**: 新しい作業（別チケット・フェーズ・手順）に移るときと、前の会話を使わない依頼（独立したレビュー・見比べ・画像を多く読む作業）のとき。続きの相談や指摘の直しの往復では付けない
- 待つのは `python3 ~/.local/share/ticket-v2/bin/codex_wait.py <%ペインID>` をバックグラウンドで1本だけ。`/model` を矢印キーで操作しない・fast モードを触らない

## レビューは書いた側の逆に任せる（個人の決まり）

レビューの担当は **差分を書いた側の逆** で決める。**Codex が書いたコードは Claude がレビューし、Claude が書いたコードは Codex がレビューする**。`/ct-verify`・`/ct-review-2pass`・`/ct-pr-turn`・`/ct-finish`・`/ct-fix-loop`・`/ct-ship` のレビューの工程すべてに当てはめる。

- **最初に作者を確かめる**: ct-ship-loop・ct-fix-loop・ct-pr-turn の F3 で Codex に実装・修正させた差分は Codex 作、Claude が自分で書いた差分（ct-ship の TDD・リファクタ・コメント記入など）は Claude 作。混ざっているときはファイル・コミット単位で分け、それぞれ逆の側に任せる
- **Codex 作 → Claude**: ct-verify のチームは Claude（`ct-verify-team`）で起動する。`dev-db second-opinion` は使わない（使っていない）
- **Claude 作 → Codex**: 連動先の Codex に `codex_send.py --new --kind deep` で独立レビューを頼む（読み取り専用・指摘だけ返させる）。Codex が使えないときはユーザーに聞く
- 他人の PR（作者は人）は、チームのスキルの決まりどおり Claude のレビューに Codex の独立レビューを重ねる
- **ユーザーが「Claude で」「Codex で」と指示したら従う**（その依頼の間だけ有効）
- レポートの最後の「チームの担当: Claude <N> / Codex <N>」はそのまま書く。Codex 作の差分で Codex 0 は決まりどおり（問題として報告しない）

（2026-11-30 ユーザー「codexで作ったものはclaudeで、claudeで作ったものはcodexに任せるってのがマイルール」「dev-db使ってないから関係ないね」。11-28 の「全てcodexに」を置き換えた。チームのスキルは git 管理なので直さない）

## 文体

- 和語（「〜を取り直す」「突き合わせる」「〜に寄せる」「見張る」など）を避け、熟語とカタカナ語で説明する
  - 例: 取り直す → 再取得 / 突き合わせる → 照合 / 裏取り → 検証 / 見張る → 監視 / 区切り → 単位・タイミング
- コード識別子・コマンド名はそのまま

## ブラウザ確認の後始末

ブラウザで確認した後（ct-browser-verify・ct-browser-runner を含む）は、ログアウトしたうえで、特に指示が無ければ確認のために開いた Chrome のタブを `close_page` で閉じる（最後の1枚は閉じられないので `about:blank` にする）。作業者（ct-browser-runner）に頼んだときは、結果が返ってから呼び出した側が閉じる（2026-11-27 ユーザー「chromeの画面がいっぱいのこって邪魔になる」。チームのスキルは git 管理なので直さない）。

## ticket_v2_project の workspace のブランチと push

環境1〜6の workspace（`~/www/ticket_v2*` のルートのリポジトリ。issue docs・`.claude/`）は **常に `release` で操作する**。`design/<番号>` など別のブランチを作らない・切り替えない。issue docs のコミットは指示があったときだけ `release` に直接行う。workspace の **push はユーザーが名指しで指示したときだけ**（「push して」がチケットのリポジトリの話なら workspace は push しない）。ほかの環境の issue docs が要るときは `git -C <この環境> fetch <相手の環境のルート> release` → `cherry-pick` で取り込む（2026-11-27 ユーザー「ticket_v2_proejctは基本的にreleaseブランチで操作して。で、pushは名指しで指示がないかぎりやらない」。チームのスキルは git 管理なので直さない）。

## 仕様 Q&A（個人で試行中・2026-11-29〜）

`~/.local/share/ticket-v2/spec-qa/<機能タグの大分類>.md`（例 `座席.md`・`抽選.md`）に「なぜその仕様か」の Q&A がある（issue docs・PR・Redmine から抽出し、release のソースと照合済み）。チームにはまだ共有していない（1〜2週間試してから決める）。

- **読む**: ct-analyze・ct-tag-analyze・ct-slack-analyze・ct-architect・ct-planner で調べ始める前に、関係する大分類のファイルを `grep -n '^### Q' ` で見出しだけ見て、関係する節だけ読む。`_要確認/` の答え（未実装・不明・推定）は根拠にしない
- **足す**: ct-issue-docs で 02_design.md を作った・直したとき、ct-issue-reconcile の報告の最後、会話で資料に無い仕様の理由を説明されたときに、残す価値のある「なぜ」を 0〜3件、候補として出す。承認されたものだけ足す（`.md` は作り直されるので直接書かず、`~/.local/share/ticket-v2/bin/spec_qa_extract.py` のまとめのデータ側に入れてから `render`）
- チームのスキル（git 管理）には書かない
- **誤った答えを見つけたら**: 本体から `_要確認/` へ移し（まとめのデータの状態を要確認に）、直した理由と根拠を残す。本来の仕様は自分（ユーザー）が判断し、迷うものはチケットの担当者に確認してから本体へ戻す
- **2週間の試行の後（2026-12-13 ごろ）**: 役に立った例・Q&A に答えが無かった例・古い答えや誤った答えで手戻りした例と、読んだ回数（補助）を報告し、チームに共有するか決めてもらう。調べる機会が少なければ延長を提案する

## GitHub の CI 待ち（gh の呼び出し回数）

GitHub API は全部の枠と hub が同じアカウントで共有し、REST は1時間5000回まで。`gh run watch` は **必ず `--interval 60` 以上を付ける**（既定は3秒ごとで、ジョブの多い CI を2本待つだけで上限に届く）。`gh run view`・`gh pr checks` を繰り返し呼ぶときも60秒以上空ける。`gh pr checks --watch` も `--interval 60` を付ける。チームのスキル（ct-ci-fix の「gh run watch で待つ」など）を実行するときもこの決まりで上書きする（2026-12-03 #14257 の CI 待ちで 0/5000 になり全枠が13:53〜14:03 止まった。ユーザー「個人の決まりに追加」）。
