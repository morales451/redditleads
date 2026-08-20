"""
reddit_lead_bot.py

A simple local lead-generation bot for a plumbing business.

It watches the `houston` and `askhouston` subreddits for new comments and
submissions, matches them against a small keyword list, and emails any matches
to your own Gmail inbox so you can follow up quickly.

Run it with:  python reddit_lead_bot.py
Stop it with: Ctrl+C
"""

import asyncio
import os
import smtplib
from email.message import EmailMessage

import asyncpraw
import asyncprawcore
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

load_dotenv()  # read credentials from the local .env file

# Reddit API credentials
REDDIT_CLIENT_ID = os.getenv("REDDIT_CLIENT_ID")
REDDIT_CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET")
REDDIT_USER_AGENT = os.getenv("REDDIT_USER_AGENT", "houston-plumbing-lead-bot/1.0")

# Gmail credentials (use a Gmail App Password, NOT your normal password)
GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")

# Subreddits to watch and keywords to match on
SUBREDDITS = "houston+askhouston"
KEYWORDS = [
    "plumber",
    "plumbing",
    "water heater",
    "clog",
    "repipe",
    "pipe burst",
    "leak",
    "rooter",
    "drain cleaning",
]

# How long to wait (seconds) before reconnecting after an API/connection error
RETRY_DELAY = 60


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------

def send_email(subject, body):
    """Send a plain-text notification email from your Gmail to yourself."""
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = GMAIL_ADDRESS
    message["To"] = GMAIL_ADDRESS
    message.set_content(body)

    # Gmail's SSL SMTP endpoint on port 465
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
        server.send_message(message)


def notify_lead(kind, author, url, snippet, keyword):
    """Build and send the lead notification email."""
    subject = f"New plumbing lead ({kind}): {keyword}"
    body = (
        f"Matched keyword: {keyword}\n"
        f"Type: {kind}\n"
        f"Author: u/{author}\n"
        f"Link: {url}\n\n"
        f"Snippet:\n{snippet}\n"
    )
    try:
        send_email(subject, body)
        print(f"[EMAIL SENT] {kind} by u/{author} -> {url}")
    except Exception as exc:  # don't let an email failure kill the stream
        print(f"[EMAIL ERROR] Could not send notification: {exc}")


# ---------------------------------------------------------------------------
# Keyword matching
# ---------------------------------------------------------------------------

def find_keyword(text):
    """Return the first matching keyword (case-insensitive substring) or None."""
    if not text:
        return None
    lowered = text.lower()
    for keyword in KEYWORDS:
        if keyword in lowered:
            return keyword
    return None


# ---------------------------------------------------------------------------
# Streams
# ---------------------------------------------------------------------------

async def watch_comments(subreddit):
    """Stream new comments and email any that match a keyword."""
    async for comment in subreddit.stream.comments(skip_existing=True):
        keyword = find_keyword(comment.body)
        if keyword:
            author = comment.author.name if comment.author else "[deleted]"
            url = f"https://www.reddit.com{comment.permalink}"
            snippet = comment.body[:500]
            notify_lead("comment", author, url, snippet, keyword)


async def watch_submissions(subreddit):
    """Stream new submissions and email any that match a keyword."""
    async for submission in subreddit.stream.submissions(skip_existing=True):
        text = f"{submission.title}\n{submission.selftext}"
        keyword = find_keyword(text)
        if keyword:
            author = submission.author.name if submission.author else "[deleted]"
            url = f"https://www.reddit.com{submission.permalink}"
            snippet = text[:500]
            notify_lead("submission", author, url, snippet, keyword)


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

async def run():
    """Authenticate, then run both streams concurrently forever."""
    reddit = asyncpraw.Reddit(
        client_id=REDDIT_CLIENT_ID,
        client_secret=REDDIT_CLIENT_SECRET,
        user_agent=REDDIT_USER_AGENT,
    )

    try:
        subreddit = await reddit.subreddit(SUBREDDITS)
        print(f"Watching r/{SUBREDDITS} for plumbing leads...")
        await asyncio.gather(
            watch_comments(subreddit),
            watch_submissions(subreddit),
        )
    finally:
        await reddit.close()


async def main():
    """Keep the bot running indefinitely, retrying after recoverable errors."""
    while True:
        try:
            await run()
        except asyncprawcore.exceptions.TooManyRequests:
            print(f"[RATE LIMIT] Sleeping {RETRY_DELAY}s before retrying...")
            await asyncio.sleep(RETRY_DELAY)
        except (
            asyncprawcore.exceptions.RequestException,
            asyncprawcore.exceptions.ResponseException,
            asyncprawcore.exceptions.ServerError,
        ) as exc:
            print(f"[CONNECTION ERROR] {exc}. Retrying in {RETRY_DELAY}s...")
            await asyncio.sleep(RETRY_DELAY)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopping. Goodbye!")
