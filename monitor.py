#!/usr/bin/env python3
"""Daily News Digest Monitor — fetches RSS feeds and emails a styled HTML digest."""

import html
import logging
import logging.handlers
import os
import re
import smtplib
import socket
import sys
import textwrap
import xml.etree.ElementTree as ET
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# Feed registry
# ---------------------------------------------------------------------------

FEEDS = [
    {"category": "financial", "name": "Reuters Business",
     "url": "https://feeds.reuters.com/reuters/businessNews"},
    {"category": "financial", "name": "Yahoo Finance",
     "url": "https://finance.yahoo.com/news/rssindex"},
    {"category": "financial", "name": "MarketWatch",
     "url": "https://feeds.marketwatch.com/marketwatch/topstories/"},
    {"category": "political", "name": "BBC World News",
     "url": "https://feeds.bbci.co.uk/news/world/rss.xml"},
    {"category": "political", "name": "The Guardian",
     "url": "https://www.theguardian.com/world/rss"},
    {"category": "political", "name": "Al Jazeera",
     "url": "https://www.aljazeera.com/xml/rss/all.xml"},
]

MAX_ARTICLES_PER_FEED = 6

# ---------------------------------------------------------------------------
# Environment loading
# ---------------------------------------------------------------------------

def load_env(env_path: Path) -> None:
    """Parse a .env file and populate os.environ (real env vars take precedence)."""
    if not env_path.exists():
        raise FileNotFoundError(
            f".env file not found at '{env_path}'. "
            "Copy .env.example to .env and fill in your credentials."
        )
    with open(env_path) as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()
            # Strip optional surrounding quotes
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1]
            os.environ.setdefault(key, value)

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

def setup_logging(log_path: Path) -> None:
    """Configure rotating file + stdout logging."""
    log_path.parent.mkdir(parents=True, exist_ok=True)

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    file_handler = logging.handlers.RotatingFileHandler(
        log_path, maxBytes=1_000_000, backupCount=3
    )
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(fmt)
    root.addHandler(stream_handler)

# ---------------------------------------------------------------------------
# Feed fetching + parsing
# ---------------------------------------------------------------------------

def fetch_feed(feed: dict, timeout: int = 15):
    """Fetch a single RSS feed. Returns raw bytes on success, None on failure."""
    url = feed["url"]
    name = feed["name"]
    try:
        resp = requests.get(
            url,
            timeout=timeout,
            headers={"User-Agent": "NewsMonitorBot/1.0"},
        )
    except requests.exceptions.RequestException as exc:
        logging.warning("Failed to fetch '%s': %s", name, exc)
        return None

    if resp.status_code != 200:
        logging.warning("Non-200 response for '%s': HTTP %d", name, resp.status_code)
        return None

    logging.info("Fetched '%s' (%d bytes)", name, len(resp.content))
    return resp.content


def _clean_description(raw: str) -> str:
    """Unescape HTML entities, strip tags, normalize whitespace, shorten."""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return textwrap.shorten(text, width=220, placeholder="…")


def parse_feed(raw_bytes: bytes, feed_name: str, max_items: int = MAX_ARTICLES_PER_FEED) -> list:
    """Parse RSS bytes into a list of article dicts."""
    try:
        root = ET.fromstring(raw_bytes)
        items = root.findall("channel/item")
        articles = []
        for item in items[:max_items]:
            title = item.findtext("title", "").strip()
            description = _clean_description(item.findtext("description", ""))
            link = item.findtext("link", "").strip()
            pub_date = item.findtext("pubDate", "").strip()
            articles.append({
                "title": title,
                "description": description,
                "link": link,
                "pub_date": pub_date,
                "feed_name": feed_name,
            })
        return articles
    except Exception as exc:
        logging.warning("Failed to parse feed '%s': %s", feed_name, exc)
        return []

# ---------------------------------------------------------------------------
# Article grouping
# ---------------------------------------------------------------------------

def group_articles(all_articles: list) -> dict:
    """Group articles by category while preserving order."""
    grouped = {"financial": [], "political": []}
    for article in all_articles:
        cat = article.get("category", "political")
        if cat in grouped:
            grouped[cat].append(article)
    return grouped

# ---------------------------------------------------------------------------
# HTML email builder
# ---------------------------------------------------------------------------

_SECTION_STYLES = {
    "financial": {"label": "Financial News", "color": "#e8a838"},
    "political": {"label": "Political News", "color": "#3a7bd5"},
}

def build_html_email(grouped_articles: dict, run_date: str) -> str:
    """Build a styled HTML email body using inline CSS."""
    hostname = socket.gethostname()

    def article_html(art: dict) -> str:
        title = html.escape(art["title"] or "(no title)")
        desc = html.escape(art["description"]) if art["description"] else ""
        link = html.escape(art["link"])
        pub_date = html.escape(art["pub_date"])
        feed_name = html.escape(art["feed_name"])

        title_part = (
            f'<a href="{link}" style="color:#1a0dab;text-decoration:none;'
            f'font-size:15px;font-weight:600;line-height:1.4;">{title}</a>'
            if link else
            f'<span style="font-size:15px;font-weight:600;line-height:1.4;">{title}</span>'
        )
        desc_part = (
            f'<p style="margin:4px 0 6px;color:#444;font-size:13px;line-height:1.5;">'
            f'{desc}</p>'
            if desc else ""
        )
        meta_part = (
            f'<small style="color:#888;font-size:11px;">'
            f'{feed_name}'
            f'{" &mdash; " + pub_date if pub_date else ""}'
            f'</small>'
        )
        return (
            f'<div style="padding:12px 0;border-bottom:1px solid #eee;">'
            f'{title_part}{desc_part}{meta_part}'
            f'</div>'
        )

    sections_html = ""
    for cat, style in _SECTION_STYLES.items():
        articles = grouped_articles.get(cat, [])
        label = style["label"]
        color = style["color"]
        if not articles:
            body_content = (
                '<p style="color:#888;font-style:italic;padding:12px 0;">'
                'No articles retrieved for this section.</p>'
            )
        else:
            body_content = "\n".join(article_html(a) for a in articles)

        sections_html += (
            f'<div style="margin-bottom:32px;">'
            f'<h2 style="margin:0 0 12px;padding:10px 14px;'
            f'border-left:5px solid {color};background:#f9f9f9;'
            f'font-size:17px;color:#222;">{label}</h2>'
            f'{body_content}'
            f'</div>'
        )

    total = sum(len(v) for v in grouped_articles.values())

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#f4f4f4;font-family:Arial,Helvetica,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f4;padding:24px 0;">
    <tr><td align="center">
      <table width="640" cellpadding="0" cellspacing="0"
             style="max-width:640px;background:#ffffff;border-radius:6px;
                    box-shadow:0 1px 4px rgba(0,0,0,0.12);overflow:hidden;">

        <!-- Header -->
        <tr>
          <td style="background:#1a1a2e;padding:28px 32px;">
            <h1 style="margin:0;color:#ffffff;font-size:22px;letter-spacing:0.5px;">
              Daily News Digest
            </h1>
            <p style="margin:6px 0 0;color:#aaa;font-size:13px;">{html.escape(run_date)}</p>
          </td>
        </tr>

        <!-- Body -->
        <tr>
          <td style="padding:28px 32px;">
            {sections_html}
            <p style="margin:8px 0 0;color:#bbb;font-size:11px;text-align:center;">
              {total} article{"s" if total != 1 else ""} retrieved &mdash;
              Generated by news-monitor on {html.escape(hostname)}
            </p>
          </td>
        </tr>

      </table>
    </td></tr>
  </table>
</body>
</html>"""

# ---------------------------------------------------------------------------
# Email sending
# ---------------------------------------------------------------------------

def send_email(
    html_body: str,
    subject: str,
    gmail_user: str,
    app_password: str,
    recipient: str,
) -> None:
    """Send HTML email via Gmail SMTP with TLS."""
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = gmail_user
        msg["To"] = recipient

        plain_text = (
            "Your email client does not support HTML. "
            "Please view this email in an HTML-capable client."
        )
        msg.attach(MIMEText(plain_text, "plain"))
        msg.attach(MIMEText(html_body, "html"))

        with smtplib.SMTP("smtp.gmail.com", 587) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(gmail_user, app_password)
            smtp.sendmail(gmail_user, recipient, msg.as_string())

        logging.info("Email sent to %s", recipient)
    except Exception as exc:
        logging.error("Failed to send email: %s", exc)

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    SCRIPT_DIR = Path(__file__).parent

    # 1. Load .env
    load_env(SCRIPT_DIR / ".env")

    # 2. Set up logging
    setup_logging(SCRIPT_DIR / "logs" / "monitor.log")

    logging.info("=== news-monitor starting ===")

    # 3. Read required env vars
    gmail_user = os.environ.get("GMAIL_USER", "")
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "")
    recipient = os.environ.get("RECIPIENT_EMAIL", "")

    missing = [k for k, v in [
        ("GMAIL_USER", gmail_user),
        ("GMAIL_APP_PASSWORD", app_password),
        ("RECIPIENT_EMAIL", recipient),
    ] if not v]
    if missing:
        logging.critical("Missing required environment variables: %s", ", ".join(missing))
        sys.exit(1)

    # 4. Fetch and parse all feeds
    all_articles = []
    for feed in FEEDS:
        raw = fetch_feed(feed)
        if raw is None:
            continue
        articles = parse_feed(raw, feed["name"])
        for art in articles:
            art["category"] = feed["category"]
        all_articles.extend(articles)
        logging.info("Parsed %d articles from '%s'", len(articles), feed["name"])

    # 5. Group articles
    grouped = group_articles(all_articles)

    # 6. Build email
    run_date = datetime.utcnow().strftime("%A, %B %-d, %Y — %H:%M UTC")
    html_body = build_html_email(grouped, run_date)

    # 7. Send email
    subject = f"Daily News Digest — {datetime.utcnow().strftime('%Y-%m-%d')}"
    send_email(html_body, subject, gmail_user, app_password, recipient)

    total = len(all_articles)
    logging.info("Run complete. Articles fetched: %d", total)


if __name__ == "__main__":
    main()
