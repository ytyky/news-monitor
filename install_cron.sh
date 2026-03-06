#!/usr/bin/env bash
# install_cron.sh — Idempotently install the news-monitor daily cron job.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
MONITOR="$SCRIPT_DIR/monitor.py"
LOG="$SCRIPT_DIR/logs/cron.log"

CRON_LINE="0 7 * * * /usr/bin/python3 $MONITOR >> $LOG 2>&1"

if crontab -l 2>/dev/null | grep -qF "monitor.py"; then
    echo "Cron job already installed — no changes made."
    echo "Run 'crontab -l' to view existing entries."
    exit 0
fi

# Append to existing crontab (or create one if absent)
(crontab -l 2>/dev/null; echo "$CRON_LINE") | crontab -

echo "Cron job installed successfully:"
echo "  $CRON_LINE"
echo ""
echo "Note: This runs at 07:00 UTC daily."
echo "Your VM timezone: $(timedatectl show --property=Timezone --value 2>/dev/null || echo 'unknown')"
echo "To change timezone: sudo timedatectl set-timezone America/New_York"
echo "Then adjust the cron hour accordingly."
echo ""
echo "Check installed jobs with: crontab -l"
