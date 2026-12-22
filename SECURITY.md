# Security policy

LeetCode Weakness Tracker handles LeetCode session cookies, so reports are taken seriously.

## Supported versions
Only the latest code on `main` is supported.

## Reporting a vulnerability
**Please don't open a public issue.** Use
[Report a vulnerability](https://github.com/Diyan4444/LC-Weakness-Tracker/security/advisories/new) and describe the problem, how to reproduce it
and what an attacker could do. Leave out real passwords, keys and personal data.

## What counts
Examples: leaking LeetCode cookies in logs, exports or error messages, or unsafe handling of an imported file.

## How the project protects data
- Cookies are read from a local `.env` that git ignores.
- All practice data stays in a local SQLite file.
