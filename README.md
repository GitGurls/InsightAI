# InsightAI

**Talk to your business data.** InsightAI is a Django application for exploring a spreadsheet or a PostgreSQL table snapshot with natural language, reusable sales metrics and interactive Plotly charts. Select **Try Demo** to explore a real retail workbook in a separate guest workspace. No API key is needed for the guided demo.

## Quick start with Docker Compose

Requirements include Docker Desktop or Docker Engine with Compose v2+, free port 8080, internet access for the initial build and UCI download, and sufficient RAM for the full workbook. Allow at least 4 GB for Docker.

1. Copy `.env.example` to `.env`. Keep this file private. Set `DJANGO_SECRET_KEY` and `POSTGRES_PASSWORD` to distinct random values. Use a URL-safe password because Compose interpolates it into the database URL. Generate each value locally with `python -c "import secrets; print(secrets.token_urlsafe(56))"`. Leave `HTTPS=0` for loopback testing.
2. Run these commands from the project root.

```sh
docker compose -p insightai-genai up -d --build --wait
docker compose -p insightai-genai exec web python manage.py check
docker compose -p insightai-genai exec web python manage.py import_demo
```

3. Visit [InsightAI](http://127.0.0.1:8080/) and select **Try Demo**. To add private files, create a regular account. The demo command is only required for the public preview and demo sessions. If the web service is still applying its first migrations, wait for Gunicorn to start before importing.

Compose starts Gunicorn, a Celery worker, PostgreSQL 17 and Redis. Only the web port is published, on loopback. The worker and web containers share a private warehouse volume. The database and uploaded files survive a regular `docker compose -p insightai-genai down`. Avoid `down -v` if you need that data. Use the same project name for subsequent commands. Set `WEB_PORT` to choose a different host port. Compose supplies internal `DATABASE_URL` and `REDIS_URL` values and disables debug mode. It uses a different database and file store from a native installation.

If UCI is unavailable inside Docker, place the original zip in the project directory and run the following.

```sh
docker compose -p insightai-genai cp retail.zip web:/tmp/retail.zip
docker compose -p insightai-genai exec web python manage.py import_demo --file /tmp/retail.zip
```

## Architecture

```mermaid
flowchart LR
  Browser["Django templates • Tailwind • vanilla JS • Plotly"] --> Django
  Django --> Auth["Auth + personal workspace"]
  Auth --> PG[(PostgreSQL metadata)]
  Django --> Upload["CSV / XLSX / XLS / approved PostgreSQL source"]
  Upload --> Worker["Celery + Redis or inline import"]
  Worker --> Profile["Pandas schema, statistics and transformations"]
  Profile --> Store[(Private DuckDB snapshot)]
  Profile --> PG
  Django --> Chat["Question + dataset-specific context"]
  Chat --> Local["Deterministic metric plans"]
  Chat --> Gemini["Google Gen AI SDK + Pydantic"]
  Gemini --> Guard["SQLGlot allowlist + column resolution"]
  Guard --> Read["Read-only execution + bound filters"]
  Local --> Read
  Store --> Read
  Read --> Results["Evidence, statistics, charts and recommendations"]
  Results --> PG
  Results --> Browser
  Results --> Files["ReportLab • OpenPyXL • CSV"]
```

- `config/` contains settings, routes and WSGI, ASGI and Celery entry points.
- `apps/accounts` uses the Django user model, profiles, sessions, password management and one workspace per owner.
- `apps/datasets` handles upload inspection, worksheets, type overrides, background processing and demo import.
- `apps/analyst` stores conversations, replies, query logs, evidence, visualizations and feedback. The streaming endpoint emits newline-delimited JSON progress, verified findings and a final structured result.
- `apps/analytics` and `services/analysis` implement sales metrics, complete-period comparisons, RFM, cohorts, retention, Pareto contributions and anomaly detection.
- `apps/dashboards` persists layouts, pins and global filters. `apps/anomalies` stores the latest unfiltered flags. `apps/reports` saves result snapshots for repeat download.
- `services/database` contains DuckDB restrictions, the PostgreSQL connector and SQL validation. `services/gemini` separates structured SQL, visualization and narrative decisions. `services/visualization` builds chart data and evidence. `static/` and `templates/` contain the UI. Fonts, icons, Plotly, Markdown and sanitization assets are bundled locally.

## Native development

The development environment uses Python 3.13, Django 5.2 LTS, Node 22, npm and PostgreSQL. Use an isolated database owned by a project-specific role. A database administrator can create a local role and database with `createuser --pwprompt --createdb insight` and `createdb --owner=insight insightai`. The test runner needs permission to create its disposable database. Use a less privileged role in production.

Use these commands in PowerShell on Windows.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
npm ci
npm run build
Copy-Item .env.example .env
```

On macOS or Linux use `python3 -m venv .venv`, `source .venv/bin/activate` and `cp .env.example .env`. Skip the copy if you already have settings. Set `DATABASE_URL` to the correct PostgreSQL URL and set `DJANGO_SECRET_KEY` before continuing.

```sh
python manage.py migrate
python manage.py check
python manage.py import_demo
python manage.py runserver 127.0.0.1:8000
```

Visit [the development site](http://127.0.0.1:8000/). Rebuild after changing Tailwind class names. `npm run build` copies vendor assets and generates `static/ui.css`. WhiteNoise serves collected assets in the container.

This Windows workspace also has a separate, ignored development cluster at `.pgdata` on port 58439. The convenience script `.\scripts\start-local.ps1` assumes PostgreSQL 18 under Program Files and the existing local environment. A fresh clone uses the standard database setup above. Never publish `.env`, `.pgdata`, `.local` or `media`.

## Configuration

| Variable | Use |
| --- | --- |
| `DJANGO_SECRET_KEY` | Required Django signing secret. Also derives the Fernet key for encrypted source connection settings. Plan a re-encryption migration before rotating it. |
| `DATABASE_URL` | Required application metadata URL, for example `postgresql://insight:password@127.0.0.1:5432/insightai`. Percent-encode reserved password characters. |
| `POSTGRES_PASSWORD` | PostgreSQL bootstrap password in Compose. Changing the value does not rotate an existing volume's password. |
| `DEBUG`, `ALLOWED_HOSTS` | Set `DEBUG=1` only in local development. Hosts are comma separated. |
| `HTTPS` | `1` enables redirects, secure session and CSRF cookies, and one day of HSTS. Configure TLS first. Set `TRUST_PROXY_HTTPS=1` only behind a trusted proxy that strips client-supplied forwarding headers and sets `X-Forwarded-Proto` itself. `HSTS_SECONDS`, `HSTS_INCLUDE_SUBDOMAINS` and `HSTS_PRELOAD` control the rollout. |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Optional server-only API key and model ID, default `gemini-3.5-flash-lite`. |
| `REDIS_URL` | Optional native broker and cache URL. Blank runs imports inline. When set, start `celery -A config.celery:app worker --loglevel=INFO --concurrency=1`, preferably in Linux or Docker. |
| `SOURCE_HOSTS`, `SOURCE_SSLMODE` | Exact comma-separated source hosts approved by the operator. Empty disables external sources. TLS defaults to `verify-full`. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | SMTP with STARTTLS for password reset. In debug mode without SMTP, reset links go to the server console. Delivery is disabled in production until SMTP is configured. |

### Optional Gemini analysis

Create an API key through [Google AI Studio](https://aistudio.google.com/apikey). Choose a [supported Gemini model](https://ai.google.dev/gemini-api/docs/models) with structured generation. Set the two Gemini variables in `.env` and restart the app, or recreate the Compose services. Never put the key in a template. See Google's [structured output guide](https://ai.google.dev/gemini-api/docs/structured-output).

Standard metrics run locally. Other questions can invoke Gemini for column-aware SQL. The model sees a redacted question, selected metadata and prior query structure. A separate chart selection and an evidence selection step can use column names, group count and a bounded sample of aggregate numbers. Numerical claims are rendered locally from validated cell coordinates. The model selects a focus and an investigation from constrained choices. It cannot supply arbitrary business figures as narrative. One SQL correction is allowed. The SDK client retries transient failures with backoff and records token usage on successful conversations. Local calculations remain available if the key is missing. Anonymous demo sessions always run locally.

Redaction is heuristic. Avoid sensitive prompts, identifying headers and highly granular results. Review provider terms and data policies before enabling the API. Paid requests can incur costs.

### Upload and query workflow

1. Open **Datasets → Add dataset**. Select UTF-8 CSV, XLSX or XLS. Inspect the headers, choose an Excel worksheet and optionally force text, number or date types. Preserve leading zeros by choosing text. The original upload stays private.
2. Alternatively, approve a PostgreSQL host in `SOURCE_HOSTS`, configure the trusted CA for libpq, and enter the database, schema and table using a dedicated read-only login. Grant CONNECT, USAGE on the intended schema and SELECT on the chosen table only. The connector checks privileges, enforces a read-only transaction, quotes identifiers and imports up to 100,000 rows. PostgreSQL snapshots are static. Re-import to refresh.
3. Review missing values, possible duplicate rows, distributions and candidate mappings. The profiler normalizes headers, converts dates to timezone-naive UTC timestamps, records coercion losses and keeps the first ten rows for preview. Check inferred business roles and units.
4. Ask a question in **AI Analyst**. Click **evidence** to highlight supporting cells, expand the SQL and compare the bound filter values. Use the filter menu for an inclusive date range and one exact category filter.
5. Change the Plotly chart type, zoom, download a PNG or pin a selected chart. In **Dashboards**, create a board, reorder widgets with the arrow controls and apply global filters. **Report** saves a snapshot for later download in **Reports**. CSV contains result rows. PDF shows a summary, bounded chart and table excerpts, available anomaly flags, recommendations and SQL. Excel includes the returned tables and query appendix.

### Example questions

- Show monthly revenue trends.
- Which products generate the most revenue?
- Who are our top 10 customers?
- Why did revenue decrease last month?
- Which countries have declining sales?
- Compare this quarter with the previous quarter.
- Are there any unusual transactions?
- Show customer retention.
- Break that down by country.
- Show only the last six months.
- Turn that into a bar chart.
- Export this analysis as a PDF.

## Demonstration data and definitions

[Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii), Daqing Chen (2012), UCI Machine Learning Repository, [DOI 10.24432/C5CG6D](https://doi.org/10.24432/C5CG6D), [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). The public preview is an adaptation with the transformations below. The workbook is downloaded separately and excluded from source control.

Run `python manage.py import_demo` or `python manage.py import_demo --file path/to/online_retail_II.xlsx`. The command also accepts the UCI zip. `--preview-only` refreshes the public aggregate preview from the imported snapshot. Import during a maintenance window if replacing a live demo file.

- Both `Year 2009-2010` and `Year 2010-2011` are included. Actual fields are Invoice, StockCode, Description, Quantity, InvoiceDate, Price, Customer ID and Country.
- The two sheets have 1,067,371 rows in total. Matching repeated occurrences across sheets removes 22,523 overlapping rows, leaving 1,044,848. A row hash and per-sheet occurrence count preserve within-sheet multiplicity. Other potential duplicates remain flagged. The source sheet is retained.
- Text identifiers remain strings. Missing customer IDs contribute to revenue but are excluded from customer measures. Missing descriptions are grouped as unknown. Invalid dates become null. Unusable dates are excluded from trends.
- Calculated line revenue is quantity times unit price in GBP. Five negative unit prices are excluded from this calculation. Zero prices are kept. Cancellation invoices beginning with C get negative amounts once. Negative quantities are preserved. The signed `line_net` measure is rounded to four decimal places. For generic uploads an existing revenue field takes precedence.
- Gross sales include positive line revenue. Net sales include returns. Orders count distinct purchase invoices excluding return lines. Customers count distinct known purchasers. Average order value divides net sales by purchase orders. Repeat purchase rate uses known purchasers with multiple purchase orders. Retention compares adjacent months. RFM uses recency from the latest observed purchase, order frequency and net spend.
- Comparisons use the last complete calendar month or quarter inferred from the source bounds and selected dates. Year-over-year compares with the equivalent period a year earlier. Missing coverage causes a refusal. The change divided by the absolute prior amount gives growth, undefined for a zero prior balance. Product and region each reconcile independently, with residual groups combined. Never sum the two views. Contributions describe observed differences. They cannot establish causality.
- Anomaly detection uses Z-scores, IQR fences, Isolation Forest, rolling deviations and percentage-change flags. Eight observations are needed and the forest starts at 32. Transaction analysis is bounded to 10,000 lines. Daily analysis uses observed days without filling gaps. An alert is a reason to investigate.

## Tests and evaluation

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --noinput
python manage.py evaluate
```

The Django suite creates a temporary database, private test upload directories and mock Gemini responses. Run it with development settings and an isolated database account. For formatting, install Ruff in the development environment, run `ruff check apps services config tests` and `ruff format apps services config tests`. Prettier is available through npm.

The [evaluation set](evaluation/questions.json) contains 36 questions with reference SQL over the prepared UCI snapshot. The [measured local results](evaluation/local-results.json) include per-case execution, agreement with reference cells, expected chart type, evidence-cell checks, elapsed time and tokens. Time is measured around the local analysis pipeline with a warm reader. Reference execution, page rendering, network and user interaction are excluded. Midnight timestamps and ISO dates are normalized. Metrics are compared to half a cent absolute tolerance. A comparison case checks the prior and current totals. The evaluator rolls back conversation writes.

Run `python manage.py evaluate --gemini` only if you intend to send demo schema and questions to the configured paid provider. It evaluates direct model SQL, chart and insight selection separately, writing `evaluation/gemini-results.json`. The local evaluation is specific to this fixture and supported questions. It does not measure Gemini quality or general natural language accuracy.

An optional Compose smoke test exercises the real worker, shared storage, demo workspace, reports and comparison endpoint with a disposable test account. Run it after importing the demo.

```sh
docker compose -p insightai-genai exec -T web python manage.py shell -c "from scripts.smoke_test import smoke_test; smoke_test()"
```

## Operational limits

- Each dataset currently represents one table or worksheet. Mappings are inferred, multi-table joins and live refresh are outside this release. Local intent recognition is bounded. Use the supported examples or configure Gemini. Verify that the selected measure and filters match the question before acting.
- Limits include 50 MB uploads, 300 MB expanded XLSX content, 150 fields, 1.2 million rows and 15 million cells. Memory use depends on cell sizes. Large imports should use Celery and worker memory limits. Generated SQL returns at most 500 rows. Statistical scans use separate bounded queries.
- SQLGlot validates a single aggregate SELECT or nonrecursive CTE against an explicit syntax and function allowlist, resolves columns, and compiles parameters. Each snapshot has a read-only DuckDB connection with locked settings, external access disabled, two threads, 512 MB memory, no temporary spill and a 12-second interrupt. These controls cannot prove that a generated query answers the intended question. Before exposing untrusted workloads publicly, isolate query workers at the OS level and enforce runtime quotas.
- Workspace ownership is enforced server-side. Public demo data is shared read-only. Demo sessions expire after a day. Establish retention and cleanup for guest accounts, files, query logs, conversations and report snapshots. Encrypt storage and backups. Protect private media from direct HTTP access. Spreadsheet formula prefixes are escaped in generated exports. PDF uses standard fonts with limited coverage for non-Latin scripts.
- For internet deployment, use TLS, a trusted reverse proxy, explicit hosts, a secrets manager, least-privilege metadata roles, SMTP, persistent backups and rate limits for signup, authentication, uploads and report downloads. Disable proxy buffering on the chat endpoint. Only enable HSTS for subdomains and preloading after verifying coverage. Run `python manage.py check --deploy` against the actual production configuration. The provided loopback configuration is for demonstration and testing.
