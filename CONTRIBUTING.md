# Contributing to LeetCode Weakness Tracker

Thanks for helping. Bug reports, ideas and code are all welcome.

## Before you start
- Search [existing issues](https://github.com/Diyan4444/LC-Weakness-Tracker/issues) first.
- For anything bigger than a small fix, open an issue before writing code.
- Security problems: don't open a public issue. Follow [SECURITY.md](SECURITY.md).
- This project follows the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up the project
Fork the repository, clone your fork, then:

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cd leetcode-weakness-tracker
streamlit run app.py
```

Never commit `.env`, LeetCode cookies or your `tracker.db`.

## Making a change
- Branch from `main`: `git checkout -b fix/short-description`.
- Keep each commit to one change, with a message that says what it does.
- Match the style of the code around your change.
- Tests must not contact LeetCode; use the mocked responses.
- Database changes need a migration in `db.py` and a test in `tests/test_db_migration.py`.

Before you push, run:

```bash
cd leetcode-weakness-tracker && pytest
```

## Pull requests
1. Push your branch and open a pull request against `main`.
2. GitHub Actions runs the checks; they should be green before merging.
3. Add a line to [CHANGELOG.md](CHANGELOG.md) under "Unreleased" if users will notice the change.

By submitting a contribution you agree that it is licensed under the project's
[MIT licence](LICENSE).
