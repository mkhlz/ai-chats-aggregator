# AI Chats Aggregator

A lightweight Python tool that continuously monitors developer communities and public feeds to discover, enrich, and archive shared AI conversation links (ChatGPT and Claude).

Shared chat links posted on platforms like Hacker News, Reddit, GitHub, or Stack Overflow often disappear or get buried over time. This project harvests public share links, fetches conversation metadata (chat title, model identifier, and creation/update timestamps), deduplicates records by chat UUID, and stores them in a local SQLite database.

---

## Supported Sources & Platforms

### Aggregators Monitored
Monitors are dynamically discovered from `monitors/` and run concurrently:
- **Hacker News** (`hacker_news`): Real-time and historical queries via the Algolia Search API (`fetch_historical` slices time into 90-day windows).
- **Reddit** (`reddit`): Optional PRAW OAuth client (when `praw` is installed and Reddit credentials are configured) with automatic fallback to public Reddit search RSS/Atom feeds.
- **GitHub** (`github`): GitHub Search API across public issues and pull requests, with rate-limit-aware historical pagination.
- **Stack Exchange** (`stack_exchange`): Stack Exchange Advanced Search API targeting Stack Overflow questions and answers.
- **Hugging Face** (`hugging_face`): Discussion boards across popular open-weight model repositories.
- **Pastebin / Rentry** (`pastebin_rentry`): Public paste feeds (`rentry.co`, `paste.debian.net`).

### Recognized AI Share Links
Defined in `core/extractor.py` via `AI_PLATFORM_DOMAINS` (extensible to additional domains):
- **OpenAI ChatGPT**: `chatgpt.com/share/<uuid>` and legacy `chat.openai.com/share/<uuid>` (normalized to `https://chatgpt.com/share/<uuid>`)
- **Anthropic Claude**: `claude.ai/share/<uuid>`

---

## Key Features

- **Plugin-style monitor discovery**: Automatically loads every `BaseMonitor` subclass in `monitors/` enabled by `ENABLED_MONITORS`.
- **Circuit breaker & request resilience**: Per-monitor `CLOSED` / `OPEN` / `HALF_OPEN` circuit breaker, User-Agent rotation, and configurable timeouts.
- **Concurrent metadata enrichment**: Fetches share pages with BeautifulSoup and regex/JSON (`__NEXT_DATA__`) parsing to extract chat titles, model names, and original timestamps.
- **SQLite archival with WAL mode**: Enforces `chat_uuid UNIQUE` deduplication, applies additive schema migrations on startup, and updates missing metadata fields without overwriting existing values.
- **Historical harvesting**: Supports targeted Hacker News backfills (`--backfill-hn`) and cross-monitor historical runs (`--historical --since-year`).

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

*(Optional)* Install `praw` if you plan to use authenticated Reddit OAuth instead of the built-in RSS search fallback:

```bash
pip install praw
```

### 2. Configuration (Optional)

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

All monitors work out of the box without API keys. Adding tokens increases API rate limits for GitHub, Stack Exchange, and Reddit:

```env
# Database & Core Settings
DATABASE_PATH=ai_links.db
LOG_LEVEL=INFO
POLL_INTERVAL_SECONDS=60

# Enabled Monitors (comma-separated list of monitor names, or 'all')
# Available: hacker_news, hugging_face, stack_exchange, pastebin_rentry, github, reddit
ENABLED_MONITORS=all

# Circuit Breaker & Request Settings
CIRCUIT_BREAKER_MAX_FAILURES=3
CIRCUIT_BREAKER_RESET_SECONDS=300
REQUEST_TIMEOUT_SECONDS=15

# Optional API Tokens
GITHUB_TOKEN=
STACKEXCHANGE_KEY=
REDDIT_CLIENT_ID=
REDDIT_CLIENT_SECRET=
REDDIT_USER_AGENT=python:ai-chats-aggregator:v1.0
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

### Backfill missing metadata for existing records
```bash
python main.py --backfill
```

### Harvest historical links
```bash
# Harvest across all enabled monitors from a starting year (default: 2022)
python main.py --historical --since-year 2022

# Harvest historical links from Hacker News only (since 2022)
python main.py --backfill-hn
```

### Optional CLI overrides
- `--db-path <path>`: Override `DATABASE_PATH` for the SQLite file.
- `--log-level <level>`: Override `LOG_LEVEL` (`DEBUG`, `INFO`, `WARNING`, `ERROR`).

---

## Database & Data Model

Links are stored in SQLite (`ai_links.db` by default) with `PRAGMA journal_mode=WAL` enabled. Deduplication is enforced at the database level via `chat_uuid UNIQUE`.

Schema fields in `shared_links`:
- `ai_platform`: Platform name (`ChatGPT` or `Claude`)
- `chat_uuid`: Extracted UUID for the shared conversation
- `canonical_url`: Normalized HTTPS share URL
- `raw_url`: Raw matched URL substring from the source text
- `source_aggregator`: Monitor name where the link was discovered (e.g., `hacker_news`, `reddit`, `github`)
- `source_url`: URL of the post, issue, discussion, or paste where the link appeared
- `author`: Post or discussion author
- `chat_title`: Scraped title of the shared conversation
- `model_name`: Extracted model identifier (when available in page metadata)
- `chat_created_at`, `chat_updated_at`: Timestamps parsed from the shared chat page
- `post_created_at`: Timestamp of the community post or issue
- `discovered_at`, `updated_at`: Local archive timestamps

---

## Project Structure

```text
ai-chats-aggregator/
├── main.py                      # CLI entry point and polling loop
├── config.py                    # Environment-backed AppConfig dataclass
├── core/
│   ├── base_monitor.py          # Abstract BaseMonitor with circuit breaker
│   ├── extractor.py             # Regex link extractor and URL canonicalizer
│   ├── metadata_fetcher.py      # Concurrent share-page metadata scraper
│   ├── orchestrator.py          # Dynamic monitor discovery and execution
│   └── resilience.py            # User-Agent rotation and backoff helpers
├── db/
│   ├── manager.py               # SQLite manager, deduplication, migrations
│   └── schema.py                # SharedLink dataclass and table DDL
├── monitors/
│   ├── github.py
│   ├── hacker_news.py
│   ├── hugging_face.py
│   ├── pastebin_rentry.py
│   ├── reddit.py
│   └── stack_exchange.py
├── tests/                       # Unit tests (pytest + requests-mock)
├── ai-chats-aggregator.service  # Sample systemd unit file
└── .env.example                 # Configuration template
```

---

## Running Tests

Run the unit test suite with `pytest`:

```bash
python -m pytest
```

---

## System Service (Linux)

A sample systemd service unit is provided in [`ai-chats-aggregator.service`](./ai-chats-aggregator.service) for running the aggregator continuously on a Linux host.

---

## License

This project is licensed under the [GNU General Public License v3.0 (GPL-3.0)](LICENSE).
