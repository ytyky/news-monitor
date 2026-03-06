# Daily News Digest Monitor

A lightweight Python script that fetches global financial and political RSS feeds,
formats them as a styled HTML email, and sends the digest daily via Gmail SMTP.

**Zero extra dependencies** — uses only `requests` (system package) and Python stdlib.

---

## Prerequisites

### 1. Gmail App Password

Gmail requires an App Password when 2-Step Verification is enabled (required for this setup):

1. Go to your Google Account → **Security** → **2-Step Verification** (enable if not already)
2. Return to Security → **App passwords** (bottom of page)
3. Select app: *Mail*, select device: *Other* → type `news-monitor` → **Generate**
4. Copy the 16-character password (format: `xxxx xxxx xxxx xxxx`)

> Regular Gmail passwords will **not** work. You must use an App Password.

### 2. Python & requests

```bash
python3 --version          # needs 3.6+
python3 -c "import requests; print(requests.__version__)"
# If missing: sudo apt install python3-requests
```

---

## Setup

```bash
# 1. Clone the repository
git clone https://github.com/youruser/news-monitor.git
cd news-monitor

# 2. Create your .env file
cp .env.example .env
nano .env   # fill in GMAIL_USER, GMAIL_APP_PASSWORD, RECIPIENT_EMAIL
```

`.env` contents:

```
GMAIL_USER=you@gmail.com
GMAIL_APP_PASSWORD=xxxx-xxxx-xxxx-xxxx
RECIPIENT_EMAIL=you@gmail.com
```

---

## Manual Test

Run the script once to verify everything works:

```bash
python3 monitor.py
```

Expected output (stdout + `logs/monitor.log`):

```
2026-03-02 07:00:01 [INFO] === news-monitor starting ===
2026-03-02 07:00:02 [INFO] Fetched 'Reuters Business' (45231 bytes)
...
2026-03-02 07:00:09 [INFO] Email sent to you@gmail.com
2026-03-02 07:00:09 [INFO] Run complete. Articles fetched: 34
```

Check your inbox for the digest email.

---

## Install Daily Cron Job

```bash
bash install_cron.sh
```

This installs the following cron entry (idempotent — safe to run multiple times):

```
0 7 * * * /usr/bin/python3 /home/ubuntu/news-monitor/monitor.py >> /home/ubuntu/news-monitor/logs/cron.log 2>&1
```

Verify installation:

```bash
crontab -l
```

---

## Timezone

The VM runs in **UTC** by default. The cron job is set to run at **07:00 UTC**.

To check your current timezone:

```bash
timedatectl
```

To change to a different timezone:

```bash
sudo timedatectl set-timezone America/New_York
# Then update the hour in crontab -e accordingly (e.g., 07:00 EST = 12:00 UTC)
```

Common UTC offsets:
| Timezone | UTC offset | Cron hour for 7 AM local |
|----------|------------|--------------------------|
| UTC | +0 | `0 7 * * *` |
| US Eastern (EST) | -5 | `0 12 * * *` |
| US Eastern (EDT) | -4 | `0 11 * * *` |
| US Pacific (PST) | -8 | `0 15 * * *` |
| UK (GMT) | +0 | `0 7 * * *` |
| CET | +1 | `0 6 * * *` |

---

## Log Monitoring

```bash
# Live tail
tail -f logs/monitor.log

# View cron output
tail -f logs/cron.log

# Last 50 lines
tail -50 logs/monitor.log
```

Logs rotate automatically at 1 MB, keeping the last 3 files (~3 MB total).

---

## Feeds

| Category | Source |
|----------|--------|
| Financial | Reuters Business |
| Financial | Yahoo Finance |
| Financial | MarketWatch |
| Political | BBC World News |
| Political | The Guardian (World) |
| Political | Al Jazeera |

Up to **6 articles per feed** are included in each digest.

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `FileNotFoundError: .env not found` | Run `cp .env.example .env` and fill in credentials |
| `CRITICAL Missing required env vars` | Check `.env` has all three variables set |
| `Failed to send email: (535, ...)` | Wrong App Password — regenerate in Google Account |
| Feed shows "No articles retrieved" | Feed URL may be down; check `logs/monitor.log` for warnings |
| Email not arriving | Check spam folder; ensure Gmail account has IMAP/SMTP enabled |
| Cron job not running | Verify `crontab -l`, check `logs/cron.log` for errors |

---

## Project Structure

```
news-monitor/
├── monitor.py          # Main script
├── .env                # Secrets (gitignored — create from .env.example)
├── .env.example        # Credentials template
├── .gitignore
├── install_cron.sh     # Idempotent cron setup
├── README.md
└── logs/               # Created automatically at runtime
    ├── monitor.log     # Rotating application log
    └── cron.log        # Cron stdout/stderr capture
```
