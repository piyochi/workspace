#!/bin/bash

# コピー元とコピー先を指定
SOURCE_NVIM_INIT="$HOME/.config/nvim/init.lua"
SOURCE_NVIM_LUA="$HOME/.config/nvim/lua/"
SOURCE_MCPHUB="$HOME/.config/mcphub/"
SOURCE_BIN="$HOME/bin/claude-monitor"
SOURCE_TMUXP="$HOME/.tmuxp/ticket_v2_project"
SOURCE_TMUXP_YAML="$HOME/.tmuxp/ticket_v2_project.yaml"
DEST_NVIM="$HOME/workspace/.config/nvim/"
DEST_NVIM_LUA="$HOME/workspace/.config/nvim/lua/"
DEST_MCPHUB="$HOME/workspace/.config/mcphub/"
DEST_BIN="$HOME/workspace/bin/"
DEST_TMUXP="$HOME/workspace/.tmuxp/ticket_v2_project/"
DEST_TMUXP_YAML="$HOME/workspace/.tmuxp/"
SOURCE_DASHBOARD="$HOME/.local/share/dev-dashboard"
DEST_DASHBOARD="$HOME/workspace/.local/share/dev-dashboard/"

# 確認プロンプトを表示
read -p "設定ファイル (nvim, mcphub, bin, tmuxp, dev-dashboard, hub) を workspace にコピーしますか？ [Y/n]: " CONFIRM

# 入力を大文字に変換して確認
CONFIRM=${CONFIRM^^} # 小文字を大文字に変換
if [[ "$CONFIRM" != "Y" && "$CONFIRM" != "" ]]; then
  echo "キャンセルしました。"
  exit 0
fi

# nvim init.lua をコピー
echo "Copying $SOURCE_NVIM_INIT to $DEST_NVIM..."
mkdir -p "$DEST_NVIM" # コピー先ディレクトリ作成
cp "$SOURCE_NVIM_INIT" "$DEST_NVIM"

# nvim lua/ をコピー（.DS_Storeを除外）
echo "Copying $SOURCE_NVIM_LUA to $DEST_NVIM_LUA..."
mkdir -p "$DEST_NVIM_LUA" # luaディレクトリを作成
rsync -av --exclude='.DS_Store' "$SOURCE_NVIM_LUA" "$DEST_NVIM_LUA"

# mcphub/ をコピー（.DS_Storeを除外）
if [ -d "$SOURCE_MCPHUB" ]; then
  echo "Copying $SOURCE_MCPHUB to $DEST_MCPHUB..."
  mkdir -p "$DEST_MCPHUB" # mcphubディレクトリを作成
  rsync -av --exclude='.DS_Store' "$SOURCE_MCPHUB" "$DEST_MCPHUB"
else
  echo "Warning: $SOURCE_MCPHUB が見つかりません。スキップします。"
fi

# claude-monitor を workspace/bin/ にコピー
if [ -f "$SOURCE_BIN" ]; then
  echo "Copying $SOURCE_BIN to $DEST_BIN..."
  cp "$SOURCE_BIN" "${DEST_BIN}claude-monitor"
  chmod +x "${DEST_BIN}claude-monitor"
else
  echo "Warning: $SOURCE_BIN が見つかりません。スキップします。"
fi

# tmuxp ticket_v2_project をコピー
if [ -d "$SOURCE_TMUXP" ]; then
  echo "Copying $SOURCE_TMUXP to $DEST_TMUXP..."
  mkdir -p "$DEST_TMUXP"
  rsync -av --exclude='.DS_Store' --exclude='*.bak-*' "$SOURCE_TMUXP/" "$DEST_TMUXP"
fi
if [ -f "$SOURCE_TMUXP_YAML" ]; then
  echo "Copying $SOURCE_TMUXP_YAML to $DEST_TMUXP_YAML..."
  cp "$SOURCE_TMUXP_YAML" "$DEST_TMUXP_YAML"
fi

# dev-dashboard をコピー（合言葉入りの config.json・パスワード等を書くメモ memo.json・cache・ログ・バックアップは git に入れない）
if [ -d "$SOURCE_DASHBOARD" ]; then
  echo "Copying $SOURCE_DASHBOARD to $DEST_DASHBOARD..."
  mkdir -p "$DEST_DASHBOARD"
  rsync -av --exclude='.DS_Store' --exclude='config.json' --exclude='memo.json' --exclude='cache/' --exclude='backup/' --exclude='*.bak-*' \
    --exclude='server.log' --exclude='__pycache__/' \
    "$SOURCE_DASHBOARD/" "$DEST_DASHBOARD"
fi

# hub（~/www/ticket_v2_hub の取りまとめ用。README・hub_status.py・na_to.py・hub_redmine.py・hub_watch.py・hub_docker.py・/na-to・/na-list・/na-redmine・/na-order・/na-watch・/na-next・/na-slot・/na-go のスキル本体）をコピー
# hub 側の .claude/settings.local.json の hook と .claude/skills/na-* のシンボリックリンクは対象外（作り方は README）
SOURCE_HUB="$HOME/.local/share/ticket-v2/hub"
DEST_HUB="$HOME/workspace/.local/share/ticket-v2/hub/"
if [ -d "$SOURCE_HUB" ]; then
  echo "Copying $SOURCE_HUB to $DEST_HUB..."
  mkdir -p "$DEST_HUB"
  rsync -av --exclude='.DS_Store' --exclude='__pycache__/' --exclude='order.json*' --exclude='watch.json*' --exclude='watch_notify.json*' --exclude='autopilot.json*' --exclude='slots.json*' --exclude='docker.json*' --exclude='docker.lock' --exclude='sent/' --exclude='progress/' --exclude='paused' --exclude='slack_dm.json*' --exclude='model_switch*' --exclude='*.bak-*' "$SOURCE_HUB/" "$DEST_HUB"  # order.json は /na-order の固定の順、watch*.json・autopilot.json・slots.json・docker.*・sent/・progress/（枠の報告）・paused（自動の依頼の一時停止）・slack_dm.json・model_switch* は監視・自動の依頼・順番待ち・hub から送った印の状態（個人の作業状態）。*.bak-* は手元のバックアップ
fi

if [ $? -eq 0 ]; then
  echo "指定されたファイルとディレクトリをワークスペースに正常にコピーしました。"
else
  echo "エラー: コピーに失敗しました。"
fi
