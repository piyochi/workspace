#!/bin/bash
# 自分（U03RCNKED）が DM（今日のスレッド・または DM 本体）に書いたら、その本文を出して終了。2分ごと
eval "$(sed -n '/SLACK_BOT_TOKEN=/p' ~/.claude/hooks/slack-dm.sh | head -1)"
CH=D0ADP8A862C; SINCE=$(date +%s)
while true; do
  TS=$(jq -r --arg d $(date +%Y-%m-%d) '.[$d] // ""' ~/.claude/slack-thread-ts.json)
  OUT=""
  [ -n "$TS" ] && OUT=$(curl -s "https://slack.com/api/conversations.replies?channel=$CH&ts=$TS&limit=200" -H "Authorization: Bearer $SLACK_BOT_TOKEN" | jq -r --argjson s $SINCE '.messages[]? | select(.user=="U03RCNKED" and (.ts|tonumber) > $s) | .text')
  [ -z "$OUT" ] && OUT=$(curl -s "https://slack.com/api/conversations.history?channel=$CH&oldest=$SINCE&limit=50" -H "Authorization: Bearer $SLACK_BOT_TOKEN" | jq -r '.messages[]? | select(.user=="U03RCNKED") | .text')
  if [ -n "$OUT" ]; then echo "SLACK_REPLY:"; echo "$OUT"; exit 0; fi
  sleep 120
done
