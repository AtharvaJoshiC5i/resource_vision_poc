# Resource Vision

Resource Vision is a web dashboard that shows who is working on what, who is free, and who is on the bench. It has four pages:

| Page | What it answers |
|------|-----------------|
| **Availability** | How many people are free, partly free, fully booked or over-booked each month? |
| **Employee 360** | What does one person's workload look like? Which projects, how many hours, which skills? |
| **Projects** | Which projects are running, who is on them, and how many hours per month? |
| **Bench** | Which non-billable people are on the bench, for how long, and with what status? |

It has two parts:

- **Frontend**: a React website (the screens). It lives in `src/`.
- **Backend**: a Python API built with FastAPI (the numbers). It lives in `backend/`.

The frontend only displays. All calculations are done in the backend.

---

## Read this first

1. **The dashboard only reads data.** It never writes to the database. The Bench page is locked to read-only in code (see "Read-only rules for Bench" below).
2. **Use fake data while developing.** Set `RV_DATA_SOURCE=demo` and the backend serves made-up people, projects and hours. Tests also use fake data only. Never put real employee records in code, tests or logs.
3. **Never commit secrets.** Database passwords live in `backend/.env`, which is not committed. Do not paste its contents anywhere.
4. **Fonts and colours are fixed.** The font is Inter. Colours are defined once in `src/index.css`. Reuse the existing ones.

---

## Run it on your computer

You need Node.js, Python 3 and (for a real database) the Microsoft ODBC driver for SQL Server.

**Backend** (the API, runs on port 8000):

```powershell
cd backend
pip install -r requirements.txt
$env:RV_DATA_SOURCE = "demo"      # fake data, no database needed
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Frontend** (the website, runs on port 5173 by default):

```powershell
npm install
npm run dev
```

The website forwards `/api` calls to the backend on port 8000 (set in `vite.config.ts`).

**Check your changes** before you finish:

```powershell
npm run lint
npm run build
cd backend
python -m pytest tests -q
```

`npm run build` also type-checks the code. The backend tests never touch a real database or network.

---

## Folder map

```
resource_vision_poc/
├── README.md                  This file
├── package.json               Frontend packages and scripts
├── vite.config.ts             Frontend build setup and the /api proxy to the backend
├── index.html                 The one HTML page the React app loads into
├── .env.example               Example frontend setting (optional API address)
├── resource_vision_queries.sql  Saved reference queries
├── POWERBI_MOCK_REPLICATION_README.md  Spec for rebuilding the dashboard in Power BI
├── docs/                      Written rules and guides (see "Documents" below)
├── public/                    Static files such as icons
│
├── src/                       FRONTEND (React + TypeScript)
│   ├── main.tsx               Starts the app
│   ├── App.tsx                The list of pages and their web addresses
│   ├── index.css              All colours, fonts and shared styles
│   ├── api/
│   │   ├── client.ts          How the website calls the backend
│   │   └── types.ts           The shape of every response from the backend
│   ├── components/
│   │   ├── layout/            Page frame: sidebar, header, filter bar, data source switch
│   │   └── ui/                Reusable pieces: KPI cards, filter dropdowns, tables, tooltips
│   ├── features/              One folder per page (see below)
│   ├── hooks/                 Small helpers: loading data, filters stored in the web address
│   └── lib/                   Plain helpers: number formatting, status colours, tags
│
└── backend/                   BACKEND (Python + FastAPI)
    ├── requirements.txt       Python packages
    ├── .env                   Your private settings (NOT in git, never share)
    ├── dbtez.env.example      Example settings for the optional DBTEZ data source
    ├── app/                   The API code (see below)
    ├── sql/rv2_schema.sql     Definition of the pre-computed rv2_* tables
    ├── scripts/               Command-line tools run by hand
    └── tests/                 Automatic tests (fake data only)
```

### Frontend pages: `src/features/`

| Folder | Page | Main files |
|--------|------|------------|
| `availability/` | Availability (`/`) | `AvailabilityPage.tsx` (page), `MonthlyStackedChart.tsx` (the charts), `AvailabilityMatrix.tsx` (status-by-month grid) |
| `employee/` | Employee 360 (`/employee`) | `EmployeePage.tsx` (one person's profile, large file), `EmployeeDirectory.tsx` (the list of people and its filters), `EmployeeSquadBar.tsx` (a saved group of people), `directoryMonth.ts` |
| `projects/` | Projects (`/projects`) | `ProjectsPage.tsx` (one project's detail), `ProjectsDirectory.tsx` (project list), `AccountUtilization.tsx` (hours by client), `projectPicker.tsx` (project search box) |
| `bench/` | Bench (`/bench`) | `BenchPage.tsx` (page), `TalentAllocation.tsx` (KPI cards, tiles, days-on-bench panel), `TalentPool.tsx` (the table), `benchFilters.ts` (filter logic), `AnchoredPopover.tsx` |

Employee 360 and Projects each have two views on one address: a list, and a detail page that opens when you pick a person or project (`?emp=` or `?project=` in the address).

### Shared frontend pieces

| File | What it does |
|------|--------------|
| `components/layout/AppShell.tsx` | Sidebar, menu and page frame. The menu entries are listed here. |
| `components/layout/pageZones.tsx` | Standard page building blocks: the filter bar (`DashboardControlDeck`), search box (`FilterSearch`), page spacing |
| `components/layout/DataSourceSwitch.tsx` | Switch between data sources while the app runs |
| `components/ui/KpiBand.tsx`, `OrgKpiStrip.tsx` | The KPI number cards |
| `components/ui/MultiSelect.tsx` | The filter dropdowns |
| `components/ui/SkillsFilter.tsx` | The skill and skill level filters |
| `components/ui/TableCard.tsx`, `tableCells.tsx`, `tableClasses.ts`, `tableStyles.ts` | Table frame, cells and styles |
| `components/ui/primitives.tsx` | Buttons, headers, loading and error blocks |
| `hooks/useApi.ts` | Loads data from the backend (cached for 30 seconds) |
| `hooks/useUrlFilters.ts` | Keeps filters in the web address so a link keeps its filters |
| `lib/status.ts` | Availability status names and their colours |
| `lib/format.ts` | Number and date formatting |

### Backend: `backend/app/`

| File or folder | What it does |
|----------------|--------------|
| `main.py` | Starts the API and attaches the routes |
| `config.py` | Reads settings from `backend/.env` and the environment |
| `database.py` | Talks to Azure SQL. `fetch_read_only` is the only call the Bench page uses. |
| `rv/routes.py` | **Every API address.** Start here to see what the website can ask for. |
| `rv/service.py` | Loads data, caches it, and chooses the data source |
| `rv/engine.py` | **The main calculation rules**: availability status, hours, capacity, Fresher or Lateral |
| `rv/views.py` | Builds each page's response (overview, directory, matrix, profile, projects) |
| `rv/sql.py`, `rv/facts.py` | The queries and loading for Availability, Employee 360 and Projects |
| `rv/skills.py`, `rv/skills_sql.py` | Skills data (name and level only) |
| `rv/demo_data.py` | The fake data used when `RV_DATA_SOURCE=demo` and in tests |
| `rv/bench.py` | Bench logic: statuses, bench days, filters, cards |
| `rv/bench_rules.py` | **All Bench constants**: status mapping, column name guesses, day buckets |
| `rv/bench_sql.py` | The Bench database queries (SELECT only) |
| `rv/bench_data.py` | Loads Bench data (real or fake) and caches it for 60 seconds |
| `rv/read_only.py` | The guard that stops anything but a plain SELECT |
| `rv/exports/` | Excel and PowerPoint downloads (`xlsx.py`, `slide.py`, `report.py`, `bench_xlsx.py`) |
| `dbtez/` | Optional alternative data source that reads through the DBTEZ API instead of SQL |

### API addresses (`backend/app/rv/routes.py`)

Availability, Employee 360 and Projects use `/api/rv/...`:

- `/meta`, `/data-source`, `/data-source/status`
- `/availability/options`, `/availability/overview`, `/availability/matrix`
- `/skills/options`
- `/accounts/utilization`
- `/employees/search`, `/employees/directory`, `/employees/{key}`, plus Excel and PowerPoint exports
- `/projects/options`, `/projects`, `/projects/{project_id}`

Bench uses `/api/bench-management/...`:

- `/workforce-overview`
- `/non-billable-employees` (cards, aging buckets and the table, all from one load)
- `/non-billable-employees/export.xlsx`

### Backend tests: `backend/tests/`

| File | Covers |
|------|--------|
| `test_engine.py` | Availability calculations |
| `test_bench.py` | The whole Bench page, including the read-only guard |
| `test_exports.py` | Excel and PowerPoint files |
| `test_skills.py`, `test_profile_tags.py`, `test_repeated_entries.py`, `test_assignment_changes.py` | Skills, tags, duplicate checks, assignment changes |
| `test_data_source_switch.py`, `test_dbtez.py` | Data source switching and the DBTEZ source |

### Scripts: `backend/scripts/`

These are run by hand. They print counts and column names only, never row values.

| Script | Purpose | Writes to the database? |
|--------|---------|-------------------------|
| `inspect_schema.py`, `profile_data.py`, `profile_data_2.py` | Look at table structure and counts | No |
| `check_facts.py` | Compare the SQL result with the Python engine | No |
| `dbtez_operator_check.py` | Health check for the DBTEZ source | No |
| `refresh_facts.py` | Builds the `rv2_*` tables | **Yes. Do not run it unless you are told to.** |

---

## How the data flows

```
Database (or demo data)  ->  backend/app/rv/  ->  API (/api/...)  ->  src/api/client.ts  ->  a page in src/features/
```

1. The backend loads rows (from Azure SQL, DBTEZ, or the demo generator).
2. `engine.py` and `bench.py` turn rows into statuses, hours and counts.
3. `views.py` and `routes.py` shape the answer for each page.
4. The page asks for it with `useApi` and draws it. Filters are kept in the web address.

### Data sources

Chosen with `RV_DATA_SOURCE`:

| Value | Meaning |
|-------|---------|
| `demo` | Fake data. Use this for development and testing. |
| `azure` | The pre-computed `rv2_*` tables in Azure SQL (default). |
| `azure_raw` | Recomputes everything from the raw tables. Slow, for checking only. |
| `dbtez` | The DBTEZ API, if listed in `RV_ALLOWED_SOURCES`. |

### Settings (environment variables)

Put these in `backend/.env` or set them in the shell. Names only are listed here. Never write real values into this file.

| Name | Purpose |
|------|---------|
| `AZURE_SQL_SERVER`, `AZURE_SQL_DATABASE`, `AZURE_SQL_USERNAME`, `AZURE_SQL_PASSWORD`, `AZURE_SQL_DRIVER`, `AZURE_SQL_TRUST_SERVER_CERTIFICATE` (or one `AZURE_SQL_CONNECTION_STRING`) | Database connection |
| `RV_DATA_SOURCE`, `RV_ALLOWED_SOURCES` | Which data source to use |
| `RV_BENCH_SCHEMA` | The database schema holding the Bench tables (default `rv1_copy`) |
| `RV_BENCH_CACHE_SECONDS` | How long Bench data is cached in memory (default 60) |
| `RV_CAPACITY_HOURS` | Hours counted as full capacity per month (default 176) |
| `RV_CACHE_SECONDS`, `RV_SKILLS_CACHE_SECONDS`, `RV_DBTEZ_CACHE_SECONDS`, `RV_VERSION_CHECK_SECONDS` | Cache timings |
| `CORS_ORIGINS`, `API_HOST`, `API_PORT` | API network settings |
| `VITE_RESOURCE_VISION_API_URL` | Optional frontend setting for a deployed API address |

---

## Key rules you should know

### Availability, Employee 360 and Projects

- The reporting window is the current month plus the next 18 months.
- Capacity is 176 hours per employed person per month.
- A person is **Fully Available**, **Partially Available**, **Fully Committed** or **Over-allocated** based on planned hours against capacity.
- **Fresher** means up to 18 months since joining. Anything above is **Lateral**.
- The full rules are in `docs/CALCULATION_SPEC.md`. Read it before changing any number.

### Bench

- **Who is on the page:** people with a Non-billable ("NB-BENCH") row in the OPS dump who also appear in the project sample. The Non-billable KPI card always equals the table row count.
- **Status and Sub-Status:**
  - A saved record in the management table wins.
  - Otherwise the source status is mapped. For example "True Bench" becomes True Bench / Available, "Profile Shared with Client" becomes True Bench / Blocked for Evaluation, and "Internal Projects" becomes BU Bench / Internal Projects.
  - Anything unknown becomes NB-Exclude. The full mapping is in `backend/app/rv/bench_rules.py`.
- **Bench days:** weekdays (Monday to Friday) after the bench start date, up to today. Holidays are not removed.
- **Day buckets:** 0-30, 31-60, 61-90, 91+.
- **Table order:** True Bench, then BU Bench, then NB-Exclude, then name A to Z.
- **Block action:** not built. The Block button is disabled.

### Read-only rules for Bench

- Bench queries are plain `SELECT` only and live in `rv/bench_sql.py`.
- Every query goes through `rv/read_only.py`, which refuses anything that is not a single SELECT. This includes INSERT, UPDATE, DELETE, MERGE, EXEC and `SELECT INTO`.
- The connection is opened read-only by intent, never commits, and always rolls back.
- To point Bench at another database, change `RV_BENCH_SCHEMA` and the connection settings. No code change is needed unless the table or column names differ.
- Also ask for a database login that only has SELECT permission.

---

## Where to change things

| I want to... | Go to |
|--------------|-------|
| Change a menu item or add a page | `src/components/layout/AppShell.tsx` and `src/App.tsx` |
| Change filters on a page | The page file in `src/features/<page>/`, and `src/components/layout/pageZones.tsx` for the layout |
| Change a KPI card | `src/components/ui/OrgKpiStrip.tsx` (Availability, Employee 360) or the page file |
| Change a colour | `src/index.css` only |
| Change an availability rule or capacity | `backend/app/rv/engine.py` and `docs/CALCULATION_SPEC.md` |
| Change what the API returns | `backend/app/rv/views.py`, `routes.py` and `src/api/types.ts` (keep the types in step) |
| Change a Bench status mapping or day bucket | `backend/app/rv/bench_rules.py` |
| Change a Bench column or table name | `backend/app/rv/bench_sql.py` and `bench_data.py` |
| Change an Excel or PowerPoint export | `backend/app/rv/exports/` |
| Add fake data for a new case | `backend/app/rv/demo_data.py` (Bench has its own in `bench_data.py`) |

When you change a response, update the backend, `src/api/types.ts` and the page together, then run the checks above.

---

## Documents (`docs/`)

| File | What is inside |
|------|----------------|
| `CALCULATION_SPEC.md` | The rules behind every number |
| `DESIGN_SYSTEM.md`, `DESIGN_SYSTEM_COLOR.md` | Layout, components and colour rules |
| `DBTEZ_OPERATOR_GUIDE.md` | How to use the DBTEZ data source |
| `STAFFING_SERVICE_DATABASE_BRIEF.md`, `STAFFING_SERVICE_HANDOFF.md` | Notes on the staffing service data |
| `POWERBI_HANDOFF_PROMPT.md`, `CALCULATION_PROMPT.md` | Hand-off prompts used earlier in the project |

`backend/README.md` has more detail on the database settings.

---

## Known limits

- Bench Days depends on a bench start column existing in the data. If the column is missing or empty, days show as a dash and a warning appears on the page.
- Block and Edit on the Bench page are not built.
- Skill family, domain, cost and "projects explored" are not shown yet, because their source columns are not confirmed.
