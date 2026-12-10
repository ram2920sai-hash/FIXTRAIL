# FixTrail

FixTrail is a local repair assessment and workshop web app. Upload a product
photo to classify visible damage, view repair steps, and compare estimated
replacement and labour costs in Indian rupees. User accounts use SQLite.
Workshop records are saved in the current browser for each account.

## Run on Windows

1. Install Python 3 if needed, then extract the ZIP.
2. In the extracted FixTrail folder, double-click Start-FixTrail-Live.cmd.
3. Enter your Gemini API key at the terminal prompt. The key is hidden as you
   type and stays in the running server's memory for that session.
4. The launcher opens http://127.0.0.1:8742/. Select Sign in, then Create an
   account to register. Sign in and select Upload product photo.
5. Keep the server window open while using FixTrail.

If another FixTrail server is running on port 8742, close its window before
starting this copy. Start-FixTrail.cmd opens the website without prompting
for a key. Accounts and workshop features work in that mode. Live photo
analysis needs a Gemini API key and an internet connection.

To launch from a terminal on any platform, run:

    python serve.py --ask-key --open

The sign-in database is created under .fixtrail-data on first launch. This
archive does not contain your accounts, sessions, passwords, or API keys.
The landing video and fonts load from external URLs and have local visual
fallbacks. Estimates are indicative. Confirm compatibility and get a shop
quote before buying parts.
