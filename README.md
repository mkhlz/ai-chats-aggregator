# AI Chats Aggregator

A lightweight Python tool that continuously monitors developer communities and public web feeds to discover, enrich, and archive shared AI conversation links (ChatGPT, Claude, v0, Perplexity, etc.).

Shared chat links posted on platforms like Hacker News, Reddit, GitHub, or StackOverflow often disappear or get lost over time. This project harvests those public share links, extracts metadata (chat title, underlying model name, timestamps), deduplicates them by unique chat ID, and saves them into a local SQLite database.

---

## Supported Sources & Platforms

### Aggregators Monitored
- **Hacker News**: Real-time & historical queries via Algolia Search API.
- **Reddit**: PRAW OAuth client with RSS search feed fallback.
- **GitHub**: Search API across public Issues, PRs, and discussions.
- **Stack Exchange**: Advanced Search API for StackOverflow.
- **Hugging Face**: Discussion boards across major model repos.
- **Pastebin / Rentry**: Public paste landing pages and markdown feeds.

### Recognized AI Share Links
- OpenAI ChatGPT (`chatgpt.com/share/...`, `chat.openai.com/share/...`)
- Anthropic Claude (`claude.ai/share/...`)
- Perplexity (`perplexity.ai/search/...`)
- v0.dev (`v0.dev/chat/...`)
- Poe, DeepSeek, and other canonical share link patterns.

---

## Quick Start

### 1. Installation

Requires **Python 3.10+**.

```bash
git clone https://github.com/mkhlz/ai-chats-aggregator.git
cd ai-chats-aggregator

python -m venv venv
# On Windows:
venv\Scripts\activate
# On Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
```

### 2. Configuration (Optional)

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

All monitors work out of the box without API keys. However, adding tokens will increase rate limits for specific APIs:

```env
DATABASE_PATH=ai_links.db
POLL_INTERVAL_SECONDS=60
ENABLED_MONITORS=all

# Optional API Tokens (increases rate limits)
GITHUB_TOKEN=
STACKEXCHANGE_KEY=
REDDIT_CLIENT_ID=
REDDIT_CLIENT_SECRET=
```

---

## Usage

### Run continuous monitoring loop
```bash
python main.py
```

### Run a single scraping pass and exit
```bash
python main.py --once
```

### View database statistics and counts
```bash
python main.py --stats
```

### Backfill missing metadata (titles, model names, creation timestamps)
```bash
python main.py --backfill
```

### Harvest historical links back to 2022
```bash
python main.py --historical --since-year 2022
```

---

## Database & Data Model

Links are stored in SQLite (`ai_links.db` by default) with WAL mode enabled. Deduplication is enforced at the database level using `chat_uuid UNIQUE`.

Key schema fields in `shared_links`:
- `ai_platform`: Platform name (e.g. ChatGPT, Claude, Perplexity)
- `chat_uuid`: Extracted unique identifier for the shared chat session
- `canonical_url`: Normalized share URL
- `source_aggregator`: Source platform where the link was posted (e.g. hacker_news, reddit)
- `source_url`: URL of the post/thread where the link was found
- `chat_title`: Scraped title of the chat session
- `model_name`: AI model used (e.g. `gpt-4o`, `claude-3-5-sonnet`)
- `chat_created_at`, `chat_updated_at`: Original timestamps from the chat payload
- `discovered_at`, `updated_at`: Local archive timestamps

---

## Running Tests

Run unit tests with `pytest`:

```bash
python -m pytest
```

---

## System Service (Linux)

A sample systemd service file is provided in [`ai-chats-aggregator.service`](./ai-chats-aggregator.service) for running the aggregator as a background service on Linux servers.

---

## License

This project is licensed under the [MIT License](LICENSE).
