#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SKILL_DIR="$SCRIPT_DIR/.."
LOG_FILE="$SKILL_DIR/cron.log"

OPENCLAW_CONFIG="$HOME/.openclaw/openclaw.json"
BOT_TOKEN="$(jq -r '.channels.discord.token' "$OPENCLAW_CONFIG")"
DM_CHANNEL="1467771004251275325"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG_FILE"; }

# Run incremental parse
OUTPUT=$(python3 "$SCRIPT_DIR/parse_fit.py" 2>&1)
NEW_COUNT=$(echo "$OUTPUT" | grep -oP 'Processed \K\d+' || echo "0")
log "Parsed $NEW_COUNT new workouts"

# Weekly summary on Mondays between 7-8 AM
if [ "$(date +%u)" = "1" ] && [ "$(date +%H)" -ge 7 ] && [ "$(date +%H)" -lt 8 ]; then
  SUMMARY=$(python3 "$SCRIPT_DIR/parse_fit.py" --stats 2>/dev/null)
  if [ -n "$SUMMARY" ]; then
    PAYLOAD=$(jq -n --arg content "**Weekly Running Report**\n\n\`\`\`\n${SUMMARY}\n\`\`\`" '{content: $content}')
    curl -s -X POST "https://discord.com/api/v10/channels/$DM_CHANNEL/messages" \
      -H "Authorization: Bot $BOT_TOKEN" \
      -H "Content-Type: application/json" \
      -d "$PAYLOAD" > /dev/null
    log "Weekly summary sent to Discord"
  fi
fi
