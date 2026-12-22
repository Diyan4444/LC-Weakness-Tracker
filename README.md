# LeetCode Weakness Tracker

**Find out which LeetCode topics you are actually weak at, using your own submission history.**

Solving 400 problems does not tell you where you struggle. This app connects to your LeetCode account, reads every submission you ever made (and whether it was Accepted, Wrong Answer, Time Limit Exceeded, and so on), and turns that into a ranked list of your weakest topics, with the reason you keep failing and a revision schedule so you do not forget what you learned.

It runs **on your own computer**. There is no website, no account to create, and your LeetCode login never leaves your machine.

---

## Table of contents

- [What it does, in plain words](#what-it-does-in-plain-words)
- [Quick start](#quick-start)
- [Connecting your LeetCode account](#connecting-your-leetcode-account)
- [The pages in the app](#the-pages-in-the-app)
- [How "weak" is decided](#how-weak-is-decided)
- [How the revision schedule works](#how-the-revision-schedule-works)
- [Privacy and safety](#privacy-and-safety)
- [What it cannot see](#what-it-cannot-see)
- [Troubleshooting](#troubleshooting)
- [CSV import format](#csv-import-format)
- [For contributors](#for-contributors)
- [License](#license)

---

![The dashboard with sample data](docs/screenshot.png)

## What it does, in plain words

Every time you press **Submit** on LeetCode, LeetCode judges your code and saves a verdict:

| Verdict | What it usually means about you |
|---|---|
| Accepted | You got it right. |
| Wrong Answer | Your logic or an edge case was wrong. |
| Time Limit Exceeded / Memory Limit Exceeded | Your idea works but is too slow. You need a better approach. |
| Runtime Error | Your code crashed (index out of range, null pointer, etc.). |
| Compile Error | Usually a typo. **Ignored** by this app. |

Each problem also has topic tags such as *Dynamic Programming*, *Binary Search* or *Math*.

The app puts those two things together. For example, if you solved 10 Dynamic Programming problems but needed 20 submissions to do it, it checks **which** of those 20 were wrong and why, then compares that to your other topics. A topic where you rarely get it right on the first try, often fail several times, or give up entirely ends up at the top of your "weak" list.

---

## Quick start

You need **Python 3.10 or newer** ([download](https://www.python.org/downloads/)) and **git**.

```bash
# 1. Get the code
git clone <this-repository-url>
cd LC_weakness_tracker

# 2. Create an isolated Python environment (one time)
python -m venv .venv

# 3. Turn it on
#    Windows PowerShell:   .venv\Scripts\Activate.ps1
#    Windows CMD:          .venv\Scripts\activate.bat
#    macOS / Linux:        source .venv/bin/activate

# 4. Install the dependencies (one time)
pip install -r requirements.txt

# 5. Start the app
cd leetcode-weakness-tracker
streamlit run app.py
```

Your browser opens at http://localhost:8501. Next time you only need steps 3 and 5.

**Want to look around first?** Open **Submission insights** and turn on **Show example data**, or go to **Import and Export** and click **Load sample data**. Neither touches your LeetCode account.

---

## Connecting your LeetCode account

LeetCode has no official API, so the app uses the same login cookie your browser uses. You copy two values from your browser into a small text file called `.env`.

1. In the main project folder (`LC_weakness_tracker/`, the one with `requirements.txt`), make a copy of `.env.example` and name it `.env`.
   ```bash
   cp .env.example .env        # Windows CMD: copy .env.example .env
   ```
2. Log in to https://leetcode.com in Chrome, Edge, Brave or Firefox.
3. Press **F12** to open developer tools.
4. Open the **Application** tab (Chrome/Edge/Brave) or the **Storage** tab (Firefox).
5. On the left, expand **Cookies** and click `https://leetcode.com`.
6. Find `LEETCODE_SESSION` and `csrftoken` and copy their **Value** column.
7. Paste them into `.env`, with no quotes or spaces:
   ```env
   LEETCODE_SESSION=paste_the_long_value_here
   LEETCODE_CSRF_TOKEN=paste_the_csrftoken_value_here
   ```
8. Save the file. In the app, open **Sync from LeetCode**, click **Reload credentials**, then **Test connection**.
9. Click **Run first full import**. This can take several minutes if you have a long history. Keep the tab open.

After that, click **Sync now** whenever you want to pull in new submissions; it only downloads what is new.

### If sync gets blocked: import from your browser

LeetCode sits behind Cloudflare, which sometimes blocks requests that come from scripts (like this app) even when your cookies are correct. Waiting does not always help. Your own browser is never blocked, so the app can use it instead:

1. In the app, open **Sync from LeetCode** and expand **Import from your browser**.
2. Copy the script shown there. It is also in [`leetcode-weakness-tracker/tools/export_leetcode_history.js`](leetcode-weakness-tracker/tools/export_leetcode_history.js), so you can read it first.
3. Open https://leetcode.com in the browser where you are logged in, press **F12**, open the **Console** tab, paste the script and press **Enter**. Chrome and Edge may ask you to type `allow pasting` first.
4. Leave the tab open until the console says **Done**. A file called `leetcode_export.json` is saved to your Downloads folder.
   - The script first reads your recent submissions quickly. LeetCode stops serving that list after a few hundred pages (you will see a `403` in the console; that is expected). The script then lists every problem you attempted and reads each one's own history, skipping problems it already has in full. With a few hundred problems this takes roughly 5 to 15 minutes, because it waits about a second between requests.
   - If anything fails, the file is **still saved** with everything collected so far and is marked as partial. Import it anyway, then run the script again later and import the new file.
5. Back in the app, upload that file and click **Import file**.

The script only reads your submission list (problem, verdict, time) and each problem's tags. It never reads your code, only talks to leetcode.com, and the file stays on your computer. You can repeat this any time; submissions you already have are skipped. You do not need `.env` for this route at all.

> **Treat these two values like a password.** Anyone who has them can act as you on LeetCode. Never share `.env`, never paste it into an issue, and never commit it (it is already in `.gitignore`). The cookie expires after a few weeks; when sync says your session expired, repeat steps 2 to 8.

---

## The pages in the app

| Page | What you use it for |
|---|---|
| **Dashboard** | Quick overview: problems tracked, problems due for revision today, your weakest topics (from your practice attempts, including manual logs). |
| **Submission insights** | Your weakest topics judged purely from LeetCode verdicts: first-try rate, failed submissions, unsolved problems, and *why* you fail (logic, speed or crashes). Pick a topic to see the exact problems that went worst. |
| **Log an attempt** | Record a practice session by hand, including things LeetCode cannot know: how long you took, or whether you looked at a hint. |
| **Sync from LeetCode** | Connect your account and download your submissions. |
| **Revision queue** | Problems you should re-solve today, weakest topics first. |
| **History** | Every attempt, with filters, and the option to delete one. |
| **Import and Export** | Load sample data, import past attempts from a CSV, or export everything. |

**Why two weakness rankings?** The **Dashboard** score is about your *practice attempts*: it uses your manual notes and time taken, only looks at your 10 most recent attempts per topic, and goes up if you have not practised a topic in a while. **Submission insights** only uses what LeetCode recorded and answers a narrower question: *when I meet a new problem in this topic, how often do I get it right?* Use the Dashboard to decide what to revise today and Submission insights to understand where your real gaps are.

---

## How "weak" is decided

### Submission insights (verdict-based)

For every problem you submitted, the app looks at your submissions in time order:

1. **Compile errors are skipped.** They are almost always typos, not a gap in understanding. Internal errors and pending submissions are skipped too.
2. **Counting stops at your first Accepted.** If you later resubmit a correct solution just to get a faster runtime, that does not count against you.
3. From what is left, each problem gets: *solved or not*, *solved on the first try or not*, and *how many failed submissions came first*.

Then, for each topic (a problem with three tags counts toward all three):

| Measure | Meaning |
|---|---|
| First try % | Share of problems you got Accepted on your first judged submission. |
| Avg fails before AC | Average failed submissions per problem before Accepted (all of them, if you never solved it). |
| Unsolved | Problems you submitted but never got Accepted. |
| Main issue | Your most common failure in this topic: Wrong Answer = logic / edge cases, TLE/MLE = too slow, Runtime Error = crashes. "Mixed" if two are tied. Other verdicts such as Output Limit Exceeded count as failures but are not given a cause. |

These are combined into a score from 0 to 100 (higher means weaker):

```
score = 100 x ( 0.40 x (1 - first_try_rate)
              + 0.35 x min(avg_fails, 4) / 4
              + 0.25 x unsolved_rate )
```

- **Weak**: 50 or more, **Okay**: 25 to 49.9, **Strong**: below 25.
- A topic needs **at least 3 problems** to be ranked. Smaller topics are listed separately.
- **Small topics are pulled toward your overall average.** The first-try rate and unsolved rate are calculated as if every topic also had 3 extra problems at your overall average. Without this, a topic where you happened to fail 2 out of 2 problems would look like your worst topic purely by bad luck. With more problems, your real numbers take over.
- Failures are capped at 4 per problem on average, so one problem with 30 wrong submissions cannot dominate a whole topic.

**Worked example.** You did 10 DP problems with 20 submissions in total:

- 4 problems Accepted on the first try (4 submissions, 0 failures)
- 5 problems that took 2 or 3 tries, mostly Wrong Answer (13 submissions, 8 failures)
- 1 problem you never solved (3 submissions, 3 failures)

So first try = 40%, unsolved = 10%, and average fails = 11 / 10 = 1.1. Before smoothing:

```
100 x (0.40 x 0.60 + 0.35 x 1.1/4 + 0.25 x 0.10) = 36.1  ->  Okay, main issue: Logic / edge cases
```

After smoothing, the score lands between about 33 and 36 depending on your overall average. If your Arrays topic sits at 85% first try with almost no failures (a score around 10), DP clearly ranks above it. A topic only reaches **Weak** when first-try success is rare *and* you fail repeatedly or leave problems unsolved.

All of these numbers are constants at the top of `verdict_analysis.py` if you want to experiment.

### Dashboard (attempt-based)

LeetCode records submissions, not practice sessions, so synced submissions of the same problem within 12 hours of each other are grouped into one **attempt**. Each attempt gets an estimated outcome:

| In that session | Estimated outcome |
|---|---|
| Accepted with 0 wrong tries | Solved cleanly |
| Accepted after 1 to 3 wrong tries | Solved, but struggled |
| Accepted after more than 3 wrong tries | Needed a hint or solution |
| Never Accepted | Could not solve |

For each topic, the app takes your **10 most recent attempts** and computes:

```
score = 100 x (0.5 x outcome_penalty + 0.3 x effort + 0.2 x staleness)
```

- **Outcome penalty**: Solved cleanly = 0, struggled = 0.4, needed a hint = 0.7, could not solve = 1.0, averaged.
- **Effort**: for manual attempts, time taken compared with 15 / 30 / 45 minutes for Easy / Medium / Hard. For synced attempts (LeetCode does not record time), wrong tries capped at 6.
- **Staleness**: how long since you last practised the topic, reaching the maximum at 60 days.
- Labels: **Weak** 60 or more, **Okay** 35 to 59.9, **Strong** below 35. A topic needs at least 3 attempts.

---

## How the revision schedule works

Each problem moves through six memory stages, a technique called spaced repetition:

| Stage | Revise again after |
|---|---|
| 0 | 1 day |
| 1 | 3 days |
| 2 | 7 days |
| 3 | 14 days |
| 4 | 30 days |
| 5 | 60 days |

Solved cleanly moves a problem up one stage. Struggled keeps it where it is. Needing a hint moves it down one stage. Could not solve resets it to stage 0. The queue shows problems from your weakest topics first. After your first sync, a big backlog is normal; just work through it from the top.

---

## Privacy and safety

- **Everything stays on your computer.** Your data lives in `leetcode-weakness-tracker/data/tracker.db`, a single file you can delete at any time.
- **The browser export script only talks to leetcode.com** and saves its file locally. It is a plain, commented file in the repo so anyone can check it.
- **Your cookie is only ever sent to leetcode.com**, to two fixed addresses (`https://leetcode.com/graphql` and `https://leetcode.com/api/submissions/`). The app has no server of its own and sends nothing anywhere else.
- **Secrets are never shown or stored**: not in the UI, not in error messages, not in the database.
- **Your code is never downloaded.** Only the verdict, timestamp and problem name of each submission.
- The app pauses between requests to avoid putting load on LeetCode.

---

## What it cannot see

- **Code you only ran with "Run"** and never submitted. Only submissions are recorded by LeetCode.
- **Whether you read the editorial or a hint** before submitting. Use **Log an attempt** for that.
- **How long you spent.** LeetCode does not record it, so synced attempts use wrong tries instead.
- **leetcode.cn** accounts are not supported, only leetcode.com.

LeetCode can change its unofficial endpoints at any time. If sync suddenly breaks for everyone, that is the most likely reason; please open an issue.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| "Missing LEETCODE_SESSION" | `.env` is not in the main project folder, or the values are empty. Check the file name is exactly `.env` (not `.env.txt`). Click **Reload credentials**. |
| "Session expired" or "not signed in" | Your cookie expired. Copy fresh values from the browser (steps 2 to 8 above). |
| "Cloudflare check blocked this app's request" | LeetCode is blocking scripted requests. Use [Import from your browser](#if-sync-gets-blocked-import-from-your-browser); it works even while the block lasts. |
| "CSRF token did not match" or "LeetCode refused the request (HTTP 403)" | Your two cookie values are stale or came from different sessions. Copy **both** again from the same logged-in tab, click **Reload credentials**, then **Test connection**. |
| "LeetCode asked us to slow down" | Too many requests. Wait 10 to 15 minutes and click **Sync now**; it continues where it stopped. |
| "N problems are missing their topic tags" | The last sync stopped before it fetched every problem's details. Run **Sync now** again. |
| Sample data mixed in with your real data | Stop the app, delete `leetcode-weakness-tracker/data/tracker.db`, start again and sync. (The "Show example data" switch on Submission insights is never saved, so it does not cause this.) |
| `streamlit` is not recognised | Your virtual environment is not active. Repeat step 3 of the quick start. |

---

## CSV import format

You can import past attempts from a UTF-8 CSV (Excel's "CSV UTF-8" works). Column names are not case-sensitive.

- Required: `title`, `difficulty`, `tags`, `date`, `time_minutes`, `outcome`
- Optional: `number`, `url`, `notes`, `wrong_tries`
- Separate multiple tags with `|`.
- `outcome` must be one of: `Solved cleanly`, `Solved, but struggled`, `Needed a hint or solution`, `Could not solve`. Put quotes around any value that contains a comma.

```csv
title,difficulty,tags,date,time_minutes,outcome,number,url,notes,wrong_tries
Two Sum,Easy,array|hash table,2025-01-01,20,Solved cleanly,1,https://leetcode.com/problems/two-sum/,Hash map single pass,0
3Sum,Medium,array|two pointers|sorting,2025-01-03,35,"Solved, but struggled",15,https://leetcode.com/problems/3sum/,Tricky duplicate handling,2
Course Schedule,Medium,graph|bfs|dfs|topological sort,2025-01-05,,Needed a hint or solution,207,https://leetcode.com/problems/course-schedule/,Looked at topological sort,4
```

Up to 2 MB and 5000 rows. Rows that exactly match an attempt you already have (same problem, date, time and outcome) are skipped.

---

## For contributors

Start with [CONTRIBUTING.md](CONTRIBUTING.md), and report security problems as described in [SECURITY.md](SECURITY.md). Contributions are welcome: bug reports, new insights, UI improvements, and support for more sites.

### Run the tests

```bash
cd leetcode-weakness-tracker
pytest
```

Tests use in-memory data and mocked HTTP responses, so they never contact LeetCode and need no credentials.

### Project structure

```
LC_weakness_tracker/
  README.md                   This file
  LICENSE                     MIT license
  requirements.txt            Python dependencies
  .env.example                Template for your LeetCode cookies (copy to .env)
  .gitignore                  Keeps .env, the database and caches out of git
  leetcode-weakness-tracker/
    app.py                    Streamlit user interface (7 pages)
    verdict_analysis.py       Topic ranking from LeetCode verdicts (Submission insights)
    analysis.py               Attempt-based topic score (Dashboard)
    scheduler.py              Spaced repetition stages and due dates
    sync_logic.py             Groups submissions into attempts, normalises tags
    sync_service.py           Runs a sync: client -> logic -> database
    leetcode_client.py        HTTP / GraphQL client for leetcode.com (cookies, retries, errors)
    db.py                     SQLite schema, migrations and queries
    validators.py             Input and CSV validation
    sample_data.py            Example attempts and example submissions
    browser_import.py         Reads and validates leetcode_export.json from the browser script
    tools/export_leetcode_history.js  Browser console script that exports your own history
    .streamlit/config.toml    Theme
    tests/                    pytest suite (one file per module)
    data/tracker.db           Your local database (created on first run, never committed)
```

### How a sync flows

1. `leetcode_client.verify_session()` checks the cookie and reads your username.
2. `leetcode_client.fetch_submissions()` pages through `/api/submissions/` (falling back to GraphQL `submissionList` if that endpoint changes). Each row is `id, slug, status, timestamp`.
3. Raw submissions are stored in the `lc_submissions` table.
4. For each new problem, `fetch_problem_details()` gets its title, difficulty and topic tags into `lc_problems`.
5. `sync_logic.build_plans()` groups submissions into attempts for the Dashboard and revision queue.
6. `verdict_analysis` reads `lc_submissions` and `lc_problems` directly for Submission insights.

The browser route replaces steps 1, 2 and 4: `tools/export_leetcode_history.js` collects the same data in the user's browser, `browser_import.parse_export()` validates the file, and `sync_service.import_browser_export()` runs steps 3, 5 and 6 with no network calls.

### Roadmap ideas

- Weight failures by difficulty (failing an Easy says more than failing a Hard).
- Show how each topic has improved over time.
- Calendar heatmap of practice days.
- leetcode.cn support.
- Configurable revision intervals.

Please never include real cookie values in issues, pull requests, logs or screenshots.

---

## License

[MIT](LICENSE) © 2026 Diyan Shah
