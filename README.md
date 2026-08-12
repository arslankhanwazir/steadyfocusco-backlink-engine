# SteadyFocusCo Backlink Engine

A free, open-source, ethical backlink prospecting and monitoring system for SteadyFocusCo.

This is an **SEO outreach automation system**, NOT a spam bot. It prioritizes:

- relevant websites
- useful resources
- low-volume/high-quality prospects
- personalized outreach
- conservative sending limits
- automatic backlink monitoring
- an emergency STOP/KILL switch

---

## 1. Installation

### Prerequisites

- Python 3.10+
- pip

### Setup

```bash
cd backlink-engine
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
```

## 2. Environment Variables

Copy the example file and fill in your values:

```bash
cp .env.example .env
```

Key variables:

| Variable                          | Description                                                                 | Default                   |
| --------------------------------- | --------------------------------------------------------------------------- | ------------------------- |
| `AUTOMATION_ENABLED`              | Master switch. When `false`, discovery/drafting continue but sending stops. | `true`                    |
| `KILL_SWITCH`                     | When `true`, ALL automation stops immediately.                              | `false`                   |
| `DATABASE_PATH`                   | Path to SQLite database file.                                               | `data/backlink_engine.db` |
| `DISCOVERY_RATE_LIMIT`            | Seconds between discovery requests (conservative).                          | `3.0`                     |
| `DISCOVERY_TIMEOUT`               | HTTP timeout for discovery requests.                                        | `15`                      |
| `DISCOVERY_MAX_RESULTS_PER_QUERY` | Max results per search query.                                               | `10`                      |
| `DUCKDUCKGO_ENABLED`              | Enable free DuckDuckGo HTML search.                                         | `true`                    |
| `BRAVE_API_KEY`                   | Optional Brave Search API key (free tier).                                  | (empty)                   |
| `SERPER_API_KEY`                  | Optional Serper.dev API key (free tier).                                    | (empty)                   |
| `MIN_OVERALL_SCORE`               | Minimum score for a prospect to be contacted.                               | `75`                      |
| `PAGE_MATCH_CONFIDENCE`           | Minimum confidence (0-1) for page matching.                                 | `0.6`                     |
| `DAILY_NEW_EMAIL_LIMIT`           | Max new outreach emails per day.                                            | `5`                       |
| `MAX_FOLLOWUPS_PER_PROSPECT`      | Max follow-ups per prospect (0-2).                                          | `2`                       |
| `FOLLOWUP1_DAYS`                  | Days before follow-up #1.                                                   | `4`                       |
| `FOLLOWUP2_DAYS`                  | Days before follow-up #2.                                                   | `7`                       |
| `SMTP_HOST`                       | SMTP server host. Leave blank for dry-run mode.                             | (empty)                   |
| `SMTP_PORT`                       | SMTP port.                                                                  | `587`                     |
| `SMTP_USER`                       | SMTP username.                                                              | (empty)                   |
| `SMTP_PASSWORD`                   | SMTP password.                                                              | (empty)                   |
| `SMTP_FROM`                       | From email address.                                                         | (empty)                   |
| `SMTP_FROM_NAME`                  | From name.                                                                  | `SteadyFocusCo`           |
| `SMTP_USE_TLS`                    | Use TLS for SMTP.                                                           | `true`                    |
| `DASHBOARD_HOST`                  | Dashboard bind host.                                                        | `127.0.0.1`               |
| `DASHBOARD_PORT`                  | Dashboard port.                                                             | `8000`                    |
| `LOG_LEVEL`                       | Logging level.                                                              | `INFO`                    |

**Never commit `.env`.** It is gitignored by default.

## 3. SQLite Setup

The database is created automatically on first run. No manual setup needed.

```bash
# The database file will be created at:
# data/backlink_engine.db
```

## 4. Running Locally

### Start the dashboard

```bash
cd backlink-engine
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 in your browser.

### Run a scheduled job manually

```bash
cd backlink-engine
python -m app.main list-jobs
python -m app.main run daily_discovery
python -m app.main run daily_qualification
python -m app.main run daily_outreach_queue
python -m app.main run daily_outreach_send
python -m app.main run daily_followups
python -m app.main run daily_backlink_check
```

## 5. Running on Ubuntu

```bash
cd /opt/backlink-engine
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your settings
nano .env
```

Run the dashboard as a service (systemd):

```ini
# /etc/systemd/system/backlink-engine.service
[Unit]
Description=SteadyFocusCo Backlink Engine
After=network.target

[Service]
User=www-data
WorkingDirectory=/opt/backlink-engine
ExecStart=/opt/backlink-engine/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable backlink-engine
sudo systemctl start backlink-engine
```

## 6. Cron Setup

Add these lines to your crontab (`crontab -e`):

```cron
# Discovery - run daily at 6am
0 6 * * * cd /opt/backlink-engine && venv/bin/python -m app.main run daily_discovery >> logs/discovery.log 2>&1

# Qualification - run daily at 7am
0 7 * * * cd /opt/backlink-engine && venv/bin/python -m app.main run daily_qualification >> logs/qualification.log 2>&1

# Outreach queue - run daily at 8am
0 8 * * * cd /opt/backlink-engine && venv/bin/python -m app.main run daily_outreach_queue >> logs/queue.log 2>&1

# Send outreach - run daily at 9am
0 9 * * * cd /opt/backlink-engine && venv/bin/python -m app.main run daily_outreach_send >> logs/send.log 2>&1

# Follow-ups - run daily at 10am
0 10 * * * cd /opt/backlink-engine && venv/bin/python -m app.main run daily_followups >> logs/followups.log 2>&1

# Backlink check - run daily at 11am
0 11 * * * cd /opt/backlink-engine && venv/bin/python -m app.main run daily_backlink_check >> logs/backlinks.log 2>&1
```

Create the logs directory first: `mkdir -p /opt/backlink-engine/logs`

## 7. n8n Integration

The engine exposes a REST API that n8n can call. Example n8n workflow:

1. **Cron Trigger** → daily at 6am
2. **HTTP Request node** → `POST http://127.0.0.1:8000/api/...` (or use the CLI via an Execute Command node)

Alternatively, use n8n's **Execute Command** node to run jobs:

```
cd /opt/backlink-engine && venv/bin/python -m app.main run daily_discovery
```

You can also trigger jobs via the dashboard API endpoints:

- `GET /api/health` - health check
- `GET /api/stats` - statistics
- `GET /api/top-opportunities` - top prospects

## 8. Email Configuration

The engine uses SMTP. Configure these in `.env`:

```
SMTP_HOST=smtp.yourprovider.com
SMTP_PORT=587
SMTP_USER=you@example.com
SMTP_PASSWORD=yourpassword
SMTP_FROM=you@example.com
SMTP_FROM_NAME=SteadyFocusCo
SMTP_USE_TLS=true
```

**Important:**

- If SMTP is not configured, the engine runs in **dry-run mode** (queues messages but never sends).
- Sending is limited to `DAILY_NEW_EMAIL_LIMIT` (default 5) per day.
- Follow-ups are limited to `MAX_FOLLOWUPS_PER_PROSPECT` (default 2).
- The engine never rotates accounts or bypasses provider limits.

## 9. Kill Switch

There are two ways to stop automation:

### Environment variable

```bash
# In .env
KILL_SWITCH=true
```

### Dashboard endpoint

```bash
# Stop all automation
curl -X POST http://127.0.0.1:8000/api/kill-switch/on

# Re-enable
curl -X POST http://127.0.0.1:8000/api/kill-switch/off
```

### Automation toggle

```bash
# Disable sending (discovery/drafting continue)
curl -X POST http://127.0.0.1:8000/api/automation/off

# Enable sending
curl -X POST http://127.0.0.1:8000/api/automation/on
```

When `AUTOMATION_ENABLED=false`, discovery and drafting continue but **sending stops**.
When `KILL_SWITCH=true`, **all** automation stops immediately.

## 10. Dashboard

Start the dashboard:

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000

The dashboard displays:

- Total prospects
- Qualified prospects
- Outreach queued
- Emails sent
- Replies
- Follow-ups
- Backlinks found
- Backlinks lost
- Referring domains
- Top opportunities (domain, page, score, opportunity type, target page, status)
- Campaign performance
- Kill switch / automation controls

## 11. CSV Export

Export endpoints (available from the dashboard):

```bash
# Prospects
curl http://127.0.0.1:8000/api/export/prospects -o prospects.csv

# Outreach
curl http://127.0.0.1:8000/api/export/outreach -o outreach.csv

# Backlinks
curl http://127.0.0.1:8000/api/export/backlinks -o backlinks.csv
```

## 12. Campaign Configuration

Campaigns are defined in `app/scheduler/jobs.py` under `CAMPAIGN_1`.

The default campaign is `brain-dump` targeting `/tools/brain-dump/`.

To add a new campaign:

1. Add a new campaign dict with `name`, `target_page`, `description`, and `queries`.
2. Add a job function that uses it (or extend `daily_discovery`).
3. The campaign is auto-created in the database on first run.

### Target pages

The SteadyFocusCo target pages are configured in `app/config.py` under `settings.target_pages`:

| Slug               | URL                                                                 |
| ------------------ | ------------------------------------------------------------------- |
| brain-dump         | https://steadyfocusco.relaxin.workers.dev/tools/brain-dump/         |
| adhd               | https://steadyfocusco.relaxin.workers.dev/adhd/                     |
| students           | https://steadyfocusco.relaxin.workers.dev/students/                 |
| productivity       | https://steadyfocusco.relaxin.workers.dev/productivity/             |
| weekly-reset       | https://steadyfocusco.relaxin.workers.dev/tools/weekly-reset/       |
| homework-breakdown | https://steadyfocusco.relaxin.workers.dev/tools/homework-breakdown/ |
| morning-routine    | https://steadyfocusco.relaxin.workers.dev/tools/morning-routine/    |
| printables         | https://steadyfocusco.relaxin.workers.dev/printables/               |
| guides             | https://steadyfocusco.relaxin.workers.dev/guides/                   |

## Running Tests

```bash
cd backlink-engine
pytest -v
```

## Project Structure

```
backlink-engine/
  app/
    main.py              # Entry point (dashboard + CLI)
    config.py            # Configuration from env vars
    database/
      db.py              # SQLite layer
      models.py          # Data models & constants
    discovery/
      search.py          # Multi-source search abstraction
      resource_pages.py  # Resource page discovery
      competitor.py      # Competitor backlink discovery
    qualification/
      scorer.py          # Quality & overall scoring
      spam_filter.py     # Spam detection
      relevance.py       # Topic relevance scoring
    matching/
      page_matcher.py    # Target page matching
    outreach/
      generator.py       # Personalized message generation
      queue.py           # Outreach queue & limits
      sender.py          # SMTP sending & safety checks
    monitoring/
      backlink_checker.py # Backlink monitoring
    scheduler/
      jobs.py            # Scheduled jobs
    dashboard/
      routes.py          # FastAPI dashboard routes
  data/
    backlink_engine.db   # SQLite database (auto-created)
  prompts/
    qualification.txt    # Qualification prompt
    outreach.txt         # Outreach prompt
  tests/                 # Test suite
  .env.example
  requirements.txt
  README.md
```

## Ethics & Safety

This system is designed for **ethical, low-volume outreach**:

- Conservative sending limits (5/day default)
- No mass spam
- No fake accounts or reviews
- No automated comments or forum spam
- No PBNs or link farms
- No CAPTCHA bypass
- No proxy rotation to evade rate limits
- No scraping behind authentication
- Respects robots.txt and rate limits
- Never fabricates facts in outreach
- Emergency kill switch always available

## License

Free and open-source. Use responsibly.
