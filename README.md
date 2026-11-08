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
cd leetcode-weakness-tracker
streamlit run app.py
```

The application will open in your web browser (default: http://localhost:8501).

---

Built by <your name>, Sophomore, BJTR
