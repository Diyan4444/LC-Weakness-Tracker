# LeetCode Weakness Tracker

Solving 400+ LeetCode problems does not tell you which patterns you are actually weak at. This app lets you log every attempt (tags, time taken, outcome), ranks your weakest topics, and schedules revision using spaced repetition.

## Why I Built This

When preparing for technical interviews, it is easy to solve many problems without realizing that you keep struggling with the same algorithmic patterns. Doing random problems creates a false sense of progress. I built this tool to identify exactly which data structures and algorithm topics I struggle with most, and to make sure I revise problems at the right intervals so I do not forget them.

## Features

- Attempt Logging: Log every practice sitting with problem number, title, difficulty, tags, time spent, outcome, and notes.
- Sync from LeetCode: Automatically import your real LeetCode submissions and problem details from your account.
- Weakness Scoring: Automatically scores and ranks topics from weakest to strongest using outcome penalties, solving effort, and staleness.
- Spaced Repetition Queue: Automatically schedules revisions across 6 stages (1, 3, 7, 14, 30, and 60-day intervals) based on past performance. Prioritizes weakest topics first.
- History with Filters: Filter and review all previous practice attempts by topic tag, outcome, difficulty, and source (Manual, CSV, LeetCode sync), with safe attempt deletion.
- CSV Import and Export: Bulk import your past attempts from CSV or export your complete history anytime.
- Sample Data: One-click button to load realistic practice data into an empty database to explore all features immediately.

## Screenshots

[Screenshot placeholder: Dashboard with metrics, top 5 weakest topics table, and weakness score bar chart]

[Screenshot placeholder: Spaced repetition revision queue showing overdue problems with quick-log revision buttons]

[Screenshot placeholder: Sync from LeetCode page showing credential status, metrics, and progress]

## How to Run

Requirements: Python 3.10 or newer.

1. Create a virtual environment:
```bash
python -m venv .venv
```

2. Activate the virtual environment:
- On Windows (PowerShell):
```powershell
.venv\Scripts\Activate.ps1
```
- On Windows (Command Prompt):
```cmd
.venv\Scripts\activate.bat
```
- On macOS and Linux:
```bash
source .venv/bin/activate
```

3. Install required packages:
```bash
pip install -r requirements.txt
```

4. Run the Streamlit application:
```bash
streamlit run app.py
```

The application will open in your web browser (default: http://localhost:8501).

## Sync from LeetCode

The "Sync from LeetCode" feature automatically imports your submission history and problem metadata from your leetcode.com account.

### Setting Up Credentials

This feature requires two session cookie values configured in a `.env` file in the project root:
- `LEETCODE_SESSION`: The value of the `LEETCODE_SESSION` cookie from your logged-in browser session.
- `LEETCODE_CSRF_TOKEN`: The value of the `csrftoken` cookie from the same session.

To set up:
1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Log in to your account at https://leetcode.com in your web browser.
3. Open your browser developer tools (F12 or right-click -> Inspect).
4. Go to the **Application** tab (Chrome, Edge, Brave) or **Storage** tab (Firefox).
5. In the left panel, expand **Cookies** and select `https://leetcode.com`.
6. Copy the string value of `LEETCODE_SESSION` and `csrftoken`.
7. Paste them into `.env`:
   ```env
   LEETCODE_SESSION=your_leetcode_session_cookie_here
   LEETCODE_CSRF_TOKEN=your_csrftoken_cookie_here
   ```
8. Save `.env`. In the app, navigate to **Sync from LeetCode** and click **Reload credentials**.

### First Run and Incremental Sync

- **First Run (Full Sync)**: The button displays "Run first full import". It downloads your full submission history, downloads and caches problem metadata, and builds practice sessions. This may take several minutes depending on account history size.
- **Incremental Sync**: Subsequent clicks show "Sync now". The app only downloads submissions newer than what is already stored locally.
- **Start Over**: An advanced expander allows deleting all synced attempts and re-syncing from scratch while preserving all manual and CSV-logged attempts.

### Privacy and Security

- **Local only**: Cookie values stay on your local machine in `.env` and are never committed (enforced by `.gitignore`).
- **Restricted target**: Cookies are sent strictly to hardcoded official endpoints (`https://leetcode.com/graphql` and `https://leetcode.com/api/submissions/`). They are never sent to any third-party or dynamic URL.
- **No secret leakage**: Secret tokens are never printed in logs, shown in the UI, stored in SQLite, or included in error messages.
- **No code inspection**: Source code of your submissions is never downloaded, read, or stored.

## How Outcomes Are Estimated

LeetCode tracks individual code submissions rather than practice sessions. The app groups counted submissions into practice sessions using the following rules:

1. **Session Grouping**: Counted submissions of the same problem with a gap of at most 12 hours (`SESSION_GAP_HOURS = 12`) belong to the same practice session. A gap greater than 12 hours begins a new session.
2. **Ignored Submissions**: Submissions with statuses `Compile Error`, `Internal Error`, `Pending`, or `Judging` do not count as practice attempts.
3. **Wrong Tries**: The count of non-accepted submissions submitted before the first accepted submission in that session.

| Session Result | Wrong Tries | Estimated Outcome |
|---|---|---|
| Has Accepted Submission | 0 | Solved cleanly |
| Has Accepted Submission | 1 to 3 | Solved, but struggled |
| Has Accepted Submission | More than 3 | Needed a hint or solution |
| No Accepted Submission | Any | Could not solve |

## How the Weakness Score Works

The weakness score is a number between 0 and 100 calculated for each topic tag. A higher score means you are weaker in that topic.

To calculate the score for a tag:
1. All attempts that include the tag are gathered and sorted from newest to oldest.
2. Only the most recent 10 attempts are used for scoring (`RECENT_WINDOW = 10`), so old mistakes do not permanently lower your score.
3. Three components are evaluated:
   - **Outcome Penalty** (Weight = 50%): Clean solves add 0.0 penalty, solving with struggle adds 0.4, needing a hint adds 0.7, and failing adds 1.0 penalty.
   - **Effort** (Weight = 30%): For manual attempts, effort is calculated from solving time vs benchmark solving times (15 min for Easy, 30 min for Medium, 45 min for Hard). For synced attempts (where time taken is unavailable from LeetCode), effort is measured by wrong tries capped at 6 (`EFFORT_TRIES_CAP = 6`). Note that for synced attempts, the outcome part and the effort part both derive from wrong tries, which is intended.
   - **Staleness** (Weight = 20%): Measures how long since you last practiced the topic, scaling up to a maximum penalty at 60 days.
4. Formula:
   `score = 100 * (0.5 * outcome_penalty + 0.3 * effort + 0.2 * staleness)`
5. Labels:
   - Weak: Score >= 60
   - Okay: Score >= 35 and < 60
   - Strong: Score < 35
   - Not enough data: Fewer than 3 total attempts for the topic (`MIN_ATTEMPTS_PER_TAG = 3`).

## How the Revision Schedule Works

The app uses spaced repetition to ensure problems are reviewed before you forget them. Each problem moves through memory stages:

| Stage | Interval | Next Revision |
|---|---|---|
| 0 | 1 day | Tomorrow |
| 1 | 3 days | In 3 days |
| 2 | 7 days | In 1 week |
| 3 | 14 days | In 2 weeks |
| 4 | 30 days | In 1 month |
| 5 | 60 days | In 2 months |

When you practice or revise a problem, the outcome updates its stage:
- Solved cleanly: Stage increases by 1 (capped at Stage 5).
- Solved, but struggled: Stage stays unchanged.
- Needed a hint or solution: Stage drops by 1 (minimum Stage 0).
- Could not solve: Stage resets immediately to Stage 0.

The schedule is always computed on the fly from your attempt history, so logging past attempts, syncing new data, or deleting an attempt never breaks the schedule.

## CSV Format

You can import attempts using a CSV file. The file should be UTF-8 encoded (UTF-8 with BOM from Excel is also supported).

Column headers (case-insensitive):
- Required: `title`, `difficulty`, `tags`, `date`, `time_minutes`, `outcome`
- Optional: `number`, `url`, `notes`, `wrong_tries`

Tags in the CSV must be separated by the `|` character.

Example CSV:
```csv
title,difficulty,tags,date,time_minutes,outcome,number,url,notes,wrong_tries
Two Sum,Easy,array|hash table,2025-01-01,20,Solved cleanly,1,https://leetcode.com/problems/two-sum/,Hash map single pass,0
3Sum,Medium,array|two pointers|sorting,2025-01-03,35,Solved, but struggled,15,https://leetcode.com/problems/3sum/,Tricky duplicate handling,2
Course Schedule,Medium,graph|bfs|dfs|topological sort,2025-01-05,,Needed a hint or solution,207,https://leetcode.com/problems/course-schedule/,Synced attempt,4
```

Limits: Files up to 2 MB and up to 5000 rows are supported. Duplicate rows with the same problem, date, time, and outcome are skipped automatically without stopping the import.

## Running Tests

The test suite uses `pytest` and verifies all validators, scheduling logic, weakness scoring rules, database migrations, session grouping, and LeetCode API error handling using in-memory data and mocked responses (no real network calls).

Run tests from inside the project directory:
```bash
pytest
```

## Project Structure

```
leetcode-weakness-tracker/
  app.py                    Streamlit user interface (6 pages)
  db.py                     SQLite database schema v2, migrations, and CRUD helpers
  validators.py             Input validation and cleaning rules
  scheduler.py              Spaced repetition stage and due date logic
  analysis.py               Topic weakness formula and effort scoring
  sync_logic.py             Pure logic for sessionizing submissions and estimating outcomes
  leetcode_client.py        Defensive HTTP and GraphQL client for leetcode.com
  sync_service.py           Orchestration glue between client, logic, and SQLite
  sample_data.py            Realistic practice attempts for quick onboarding
  tests/
    test_validators.py      Unit tests for input validation and CSV parsing
    test_scheduler.py       Unit tests for spaced repetition logic and priority ordering
    test_analysis.py        Unit tests for weakness and effort scoring
    test_sync_logic.py      Unit tests for session intervals and outcome rules
    test_leetcode_client.py Unit tests for HTTP error handling and secret protection
    test_sync_service.py    Unit tests for full and incremental sync orchestration
    test_db_migration.py    Unit tests for v0 to v2 schema migration and rollback
  .streamlit/
    config.toml             Streamlit theme configuration (LeetCode orange)
  requirements.txt          Exact project dependencies
  .env.example              Template for local LeetCode session cookies
  README.md                 Project documentation
  .gitignore                Ignored files and folders (.env, *.db, data/, etc.)
```

The database directory `data/` and file `data/tracker.db` are created automatically when the app runs for the first time.

## Assumptions

- Single workspace folder: All project files are located inside `leetcode-weakness-tracker/`. If you start in the parent directory, navigate into `leetcode-weakness-tracker/` before running commands.
- Duplicate detection: During CSV import, an attempt is considered duplicate if an attempt for the same problem already exists with the same date, time in minutes, and outcome (evaluated NULL-safely).
- Problem matching: When logging or syncing an attempt, problems are identified by LeetCode number first, then by title (case-insensitive). If an existing problem has no number and a number is provided, the number is saved to that problem. If a given number and title match two different problems in the database, the attempt is rejected to prevent data conflicts.
- Local time: Dates are based on the local machine's `datetime.date.today()` to reflect the user's actual calendar day.
- Revision queue pre-fill: The quick revision log in the revision queue pre-fills a time of 20 minutes, which can be modified before saving.
- Session gap: Consecutive submissions of the same problem separated by at most 12 hours belong to one practice session.
- Effort fallback: LeetCode does not record time spent per problem, so synced attempts use wrong tries as the effort metric.

## Limitations

- Unofficial endpoints: LeetCode provides no official public API; endpoints and response schemas can change without notice.
- Time taken unavailable: Synced attempts lack solving duration; wrong tries are used to estimate effort.
- Estimates, not facts: Synced outcomes are heuristics based on submission history.
- leetcode.com only: Chinese endpoint (leetcode.cn) is not supported.
- Expiring cookies: LeetCode session cookies expire over time and must be refreshed manually.
- Bot protection: Excessive requests may trigger Cloudflare bot protection.
- Sample data before syncing: If sample data was loaded, stop the app and delete `data/tracker.db` before performing your first personal LeetCode sync.
- Single user: Designed for one person practicing locally on their computer.

## Future Ideas

- Streak and consistency tracker: Visual calendar heatmap showing daily practice activity.
- Custom repetition intervals: Option to configure the spaced repetition stage days in settings.
- Tag correlation matrix: Identifying which pairs of algorithmic tags frequently appear together in your weak problems.

---

Built by <your name>, Sophomore, BJTR
