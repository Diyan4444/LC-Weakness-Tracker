"""LeetCode Weakness Tracker - Streamlit Web Application."""

from __future__ import annotations

import csv
import datetime
import io
from pathlib import Path
from typing import Any
import pandas as pd
import streamlit as st

import analysis
import browser_import
import db
import leetcode_client
import sample_data
import scheduler
import sync_service
import verdict_analysis
from validators import (
    COMMON_TAGS,
    OUTCOME_KEY_TO_LABEL,
    OUTCOME_LABEL_TO_KEY,
    clean_attempt_input,
    parse_csv_attempt_row,
)

# Page configuration
st.set_page_config(page_title="LeetCode Weakness Tracker", layout="wide")

# Initialise database on startup with migration protection
try:
    db.init_db()
except RuntimeError as err:
    st.error(str(err))
    st.stop()

# Dropdown options for revision queue size
REVISION_SHOW_OPTIONS: list[int] = [5, 10, 20, 50]

SOURCE_KEY_TO_LABEL: dict[str, str] = {
    "manual": "Manual",
    "csv": "CSV",
    "leetcode_sync": "LeetCode sync",
}
SOURCE_LABEL_TO_KEY: dict[str, str] = {
    "Manual": "manual",
    "CSV": "csv",
    "LeetCode sync": "leetcode_sync",
}


def get_current_date() -> datetime.date:
    """Return local today date without timezone conversion."""
    return datetime.date.today()


def render_sidebar() -> str:
    """Render the application sidebar with title, navigation, and student caption."""
    st.sidebar.title("LeetCode Weakness Tracker")
    st.sidebar.markdown(
        "Track practice attempts, identify weak patterns, and schedule revisions."
    )

    pages = [
        "Dashboard",
        "Submission insights",
        "Log an attempt",
        "Sync from LeetCode",
        "Revision queue",
        "History",
        "Import and Export",
    ]
    page = st.sidebar.radio("Navigation", pages)

    st.sidebar.markdown("---")
    st.sidebar.caption("Open source (MIT) · Built by Diyan Shah")
    return page


def page_dashboard(today: datetime.date) -> None:
    """Render the main overview metrics, top weak topics, and weakness chart."""
    st.header("Dashboard")

    last_sync = db.get_sync_state("last_sync_at")
    if last_sync:
        st.caption(f"Last synced: {last_sync}")

    attempts_df = db.get_attempts_df()

    if attempts_df.empty:
        st.info(
            "No attempts yet. Log your first attempt, or load sample data from "
            "the Import and Export page."
        )
        return

    # Revision queue calculation
    revision_df = scheduler.build_revision_table(attempts_df, today)
    due_today_count = 0
    if not revision_df.empty:
        due_today_count = len(
            revision_df[revision_df["status"].isin(["Overdue", "Due today"])]
        )

    # Weakness analysis
    tags_df = analysis.build_tag_table(attempts_df, today)

    # Scored tags have non-NaN score (total_attempts >= MIN_ATTEMPTS_PER_TAG)
    scored_tags = tags_df[tags_df["score"].notna()] if not tags_df.empty else pd.DataFrame()

    weakest_topic_text = "Not enough data yet"
    if not scored_tags.empty:
        # Highest score is first row due to sorting
        weakest_topic_text = scored_tags.iloc[0]["tag"]

    # 4 Metric Cards
    col1, col2, col3, col4 = st.columns(4)
    total_problems = attempts_df["problem_id"].nunique()
    total_attempts = len(attempts_df)

    col1.metric("Problems tracked", total_problems)
    col2.metric("Total attempts", total_attempts)
    col3.metric("Due for revision today", due_today_count)
    col4.metric("Weakest topic", weakest_topic_text)

    if due_today_count >= 25:
        st.caption(
            "A big backlog right after your first sync is normal. "
            "Work through the weakest topics first."
        )

    st.markdown("---")

    # If there is data but no tag has enough attempts
    if scored_tags.empty:
        st.info(
            "Each topic needs at least 3 attempts before a weakness score can be calculated. "
            "Continue logging your problem attempts to unlock topic rankings."
        )
        return

    # Top 5 Weakest Topics
    st.subheader("Your 5 weakest topics")
    top_5 = scored_tags.head(5).copy()
    display_top_5 = top_5[["tag", "score", "label", "total_attempts"]].rename(
        columns={
            "tag": "Topic",
            "score": "Score",
            "label": "Label",
            "total_attempts": "Attempts",
        }
    )
    st.dataframe(display_top_5, hide_index=True, width="stretch")

    # Weakness score by topic chart
    st.subheader("Weakness score by topic")
    chart_data = scored_tags.set_index("tag")[["score"]]
    st.bar_chart(chart_data)


def page_submission_insights() -> None:
    """Rank topics by LeetCode verdicts: first-try rate, failed submissions, unsolved problems."""
    st.header("Submission insights")
    st.markdown(
        "Built from every judged submission you synced from LeetCode. For each problem, only "
        "submissions **up to your first Accepted** count, and compile errors are ignored."
    )

    submissions = db.get_all_submissions()
    catalog = db.get_catalog()
    if not submissions:
        st.info(
            "No LeetCode submissions yet. Run a sync from the **Sync from LeetCode** page, "
            "or turn on the example below to see what this page shows."
        )
        if not st.toggle("Show example data", value=False):
            return
        submissions, catalog = sample_data.get_sample_submissions()
        st.warning("You are looking at made-up example data. It is not saved anywhere.")

    problems = verdict_analysis.build_problem_table(submissions, catalog)
    table = verdict_analysis.build_verdict_table(submissions, catalog)
    if problems.empty:
        st.info("None of your synced submissions were judged yet (only compile errors or pending).")
        return

    missing = problems[~problems["has_details"]]
    if not missing.empty:
        st.warning(
            f"{len(missing)} problem(s) are missing their topic tags (the last sync probably stopped "
            "early). They are left out of the topic ranking until you run **Sync now** again."
        )

    n = len(problems)
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Problems submitted", n)
    col2.metric("First-try Accepted", f"{problems['first_try'].mean():.0%}")
    col3.metric("Avg failed submissions", f"{problems['fails'].mean():.2f}")
    col4.metric("Tried but unsolved", int((~problems["solved"]).sum()))

    ranked = table[table["score"].notna()]
    st.markdown("---")
    if ranked.empty:
        st.info(
            f"Each topic needs at least {verdict_analysis.MIN_PROBLEMS_PER_TAG} problems "
            "before it is ranked. Keep solving and sync again."
        )
    else:
        st.subheader("Topics ranked weakest first")
        display = ranked.assign(first_try_rate=(ranked["first_try_rate"] * 100).round(0)).rename(columns={
            "tag": "Topic", "score": "Score", "label": "Label", "problems": "Problems",
            "first_try_rate": "First try %", "avg_fails_before_ac": "Avg fails before AC",
            "unsolved": "Unsolved", "main_issue": "Main issue",
        })[["Topic", "Score", "Label", "Problems", "First try %", "Avg fails before AC", "Unsolved", "Main issue"]]
        st.dataframe(display, hide_index=True, width="stretch")

        st.subheader("How you fail, by topic")
        st.caption("Wrong Answer = logic or edge cases. TLE/MLE = the approach is too slow. Runtime Error = crashes.")
        mix = ranked.set_index("tag")[["wrong_answer", "too_slow", "runtime_error"]].rename(columns={
            "wrong_answer": "Wrong Answer", "too_slow": "TLE / MLE", "runtime_error": "Runtime Error",
        })
        st.bar_chart(mix)

    unranked = table[table["score"].isna()]
    if not unranked.empty:
        with st.expander(f"Topics with too few problems to rank ({len(unranked)})"):
            st.dataframe(
                unranked[["tag", "problems", "solved", "unsolved", "avg_fails_before_ac"]].rename(columns={
                    "tag": "Topic", "problems": "Problems", "solved": "Solved",
                    "unsolved": "Unsolved", "avg_fails_before_ac": "Avg fails before AC",
                }),
                hide_index=True, width="stretch",
            )

    st.markdown("---")
    st.subheader("Problems in a topic")
    if table.empty:
        return
    tags = sorted(table["tag"].tolist())
    default_idx = tags.index(ranked.iloc[0]["tag"]) if not ranked.empty else 0
    chosen = st.selectbox("Topic", tags, index=default_idx)
    in_tag = problems[problems["tags"].apply(lambda t: chosen in t)].copy()
    in_tag["Status"] = in_tag.apply(
        lambda r: "First try" if r["first_try"] else ("Solved" if r["solved"] else "Unsolved"), axis=1
    )
    in_tag = in_tag.sort_values(["solved", "fails"], ascending=[True, False])
    st.dataframe(
        in_tag[["title", "difficulty", "Status", "fails", "wrong_answer", "too_slow", "runtime_error", "other_fail"]].rename(columns={
            "title": "Problem", "difficulty": "Difficulty", "fails": "Failed submissions",
            "wrong_answer": "WA", "too_slow": "TLE/MLE", "runtime_error": "RE", "other_fail": "Other",
        }),
        hide_index=True, width="stretch",
    )


def page_log_attempt(today: datetime.date) -> None:
    """Render the form to log a problem attempt."""
    st.header("Log an attempt")

    if "last_log_success" in st.session_state:
        msg = st.session_state.pop("last_log_success")
        st.success(msg)

    clear_form = st.session_state.pop("clear_log_form", False)

    with st.form("log_attempt_form", clear_on_submit=clear_form):
        col_num, col_title = st.columns([1, 3])
        with col_num:
            raw_number = st.text_input(
                "LeetCode number (optional)",
                placeholder="e.g. 1",
                help="Positive integer number.",
            )
        with col_title:
            raw_title = st.text_input(
                "Problem title",
                placeholder="e.g. Two Sum",
            )

        col_diff, col_url = st.columns([1, 2])
        with col_diff:
            difficulty = st.selectbox(
                "Difficulty",
                ["Easy", "Medium", "Hard"],
                index=1,
            )
        with col_url:
            raw_url = st.text_input(
                "Problem URL (optional)",
                placeholder="https://leetcode.com/problems/...",
            )

        selected_tags = st.multiselect("Tags", COMMON_TAGS)
        extra_tags_input = st.text_input(
            "Extra tags (optional, comma separated)",
            placeholder="e.g. interval tree, simulation",
        )

        col_date, col_time = st.columns(2)
        with col_date:
            attempt_date = st.date_input("Date", value=today, max_value=today)
        with col_time:
            time_minutes = st.number_input(
                "Time taken (minutes)",
                min_value=1,
                max_value=600,
                value=30,
                step=1,
            )

        outcome_labels = [
            "Solved cleanly",
            "Solved, but struggled",
            "Needed a hint or solution",
            "Could not solve",
        ]
        outcome_label = st.selectbox("Outcome", outcome_labels)

        notes = st.text_area("Notes (optional)", max_chars=500)

        submitted = st.form_submit_button("Save attempt")

    if submitted:
        extra_list = [t.strip() for t in extra_tags_input.split(",") if t.strip()]
        combined_tags = list(selected_tags) + extra_list

        raw_payload = {
            "number": raw_number.strip() if raw_number else None,
            "title": raw_title,
            "difficulty": difficulty,
            "url": raw_url,
            "tags": combined_tags,
            "attempted_on": attempt_date,
            "time_minutes": time_minutes,
            "outcome": outcome_label,
            "notes": notes,
        }

        cleaned, errors = clean_attempt_input(raw_payload, today=today, require_time=True)

        if errors:
            for err in errors:
                st.error(err)
            return

        try:
            result = db.add_attempt(cleaned, source="manual")
        except ValueError as e:
            st.error(str(e))
            return

        all_attempts = db.get_attempts_df()
        prob_attempts = all_attempts[all_attempts["problem_id"] == result["problem_id"]]
        attempts_tuples = [
            (row["attempted_on"], row["attempt_id"], row["outcome"])
            for _, row in prob_attempts.iterrows()
        ]
        sched = scheduler.compute_schedule(attempts_tuples)
        due_str = sched["due_date"].isoformat() if sched and sched["due_date"] else "N/A"

        if result["created_problem"]:
            msg = (
                f"Created new problem '{cleaned['title']}' and logged attempt. "
                f"Next revision due on {due_str}."
            )
        else:
            msg = (
                f"Added attempt to existing problem '{cleaned['title']}'. "
                f"Existing problem details (difficulty and tags) were kept unchanged. "
                f"Next revision due on {due_str}."
            )

        st.session_state["clear_log_form"] = True
        st.session_state["last_log_success"] = msg
        st.rerun()


def page_sync_leetcode() -> None:
    """Render the LeetCode session synchronization page."""
    st.header("Sync from LeetCode")
    st.write(
        "Imports your submissions from your own LeetCode account, estimates outcomes from "
        "wrong tries, does not read your code, and takes a few minutes the first time."
    )

    # 1. Setup Status
    st.subheader("Setup status")
    cred_stat = leetcode_client.credentials_status()

    if cred_stat["env_file_found"]:
        st.success(".env file found.")
    else:
        st.error(".env file missing.")

    col_s1, col_s2 = st.columns(2)
    with col_s1:
        if cred_stat["LEETCODE_SESSION"] == "set":
            st.success("LEETCODE_SESSION: set")
        else:
            st.error("LEETCODE_SESSION: missing")

    with col_s2:
        if cred_stat["LEETCODE_CSRF_TOKEN"] == "set":
            st.success("LEETCODE_CSRF_TOKEN: set")
        else:
            st.error("LEETCODE_CSRF_TOKEN: missing")

    if st.button("Reload credentials"):
        leetcode_client.reload_credentials()
        st.rerun()

    # 2. Instructions expander
    with st.expander("How to get your cookies"):
        st.markdown("""
1. Log in to **leetcode.com** in your browser.
2. Open your browser developer tools (press **F12** or right-click and choose Inspect).
3. Open the **Application** tab (Chrome, Edge, Brave) or the **Storage** tab (Firefox).
4. Under Storage, expand **Cookies** and select `https://leetcode.com`.
5. Locate the cookie named `LEETCODE_SESSION` and copy its value.
6. Locate the cookie named `csrftoken` and copy its value.
7. In the main project folder (the one with `requirements.txt`, one level above `app.py`), copy `.env.example` to a new file named `.env`.
8. Paste the values into `.env`:
   ```
   LEETCODE_SESSION=your_session_cookie_here
   LEETCODE_CSRF_TOKEN=your_csrftoken_here
   ```
9. Save the file and click the **Reload credentials** button above.

*Warning: Treat these cookie values like passwords. Never share or commit your `.env` file. Cookies expire after some time; when they do, copy fresh values into `.env`.*
*Note: Menu names and tab names can differ slightly between browser versions.*
""")

    # 3. Connection Test
    if st.button("Test connection"):
        try:
            username = leetcode_client.verify_session()
            st.success(f"Connected as {username}")
        except leetcode_client.LeetCodeError as le:
            st.error(str(le))
        except Exception as exc:
            st.error(f"Something unexpected went wrong: {type(exc).__name__}")

    st.markdown("---")

    # 4. Sync stats
    st.subheader("Sync status")
    stats = db.get_sync_stats()
    # Filled in at the end of the page so it reflects an import or sync that just ran.
    stats_slot = st.empty()

    # 5. Sync trigger button
    is_first_sync = stats["last_full_sync_at"] is None
    button_label = "Run first full import" if is_first_sync else "Sync now"

    if is_first_sync:
        st.info("A first full import downloads your submission history and can take several minutes. Please do not close this page while it runs.")

    if st.button(button_label, disabled=st.session_state.get("sync_running", False)):
        st.session_state["sync_running"] = True
        progress_bar = st.progress(0)
        progress_text = st.empty()

        def on_progress(phase: str, done: int, total: int | None, message: str):
            progress_text.text(f"[{phase}] {message}")
            if total and total > 0:
                pct = min(max(done / total, 0.0), 1.0)
                progress_bar.progress(pct)

        try:
            report = sync_service.run_sync(full=is_first_sync, progress_cb=on_progress)
            st.session_state["last_sync_report"] = report
            progress_bar.progress(1.0)
            progress_text.text("Synchronization complete.")
        except leetcode_client.LeetCodeError as le:
            st.error(str(le))
        except Exception as exc:
            st.error(f"Something unexpected went wrong: {type(exc).__name__}")
        finally:
            st.session_state["sync_running"] = False

    # 5b. Browser import fallback (no requests from this app, so Cloudflare cannot block it)
    import_open = bool(st.session_state.get("browser_export_file")) or "browser_import_result" in st.session_state
    with st.expander("Import from your browser (use this if sync gets blocked)", expanded=import_open):
        st.markdown(
            "If sync keeps failing with a Cloudflare / bot-protection message, let your own "
            "logged-in browser download your history instead. It reads only your submission "
            "list and problem tags (never your code) and saves a file to your Downloads folder.\n\n"
            "1. Open **https://leetcode.com** in the browser where you are logged in.\n"
            "2. Press **F12** and open the **Console** tab. Chrome and Edge may ask you to type "
            "`allow pasting` first.\n"
            "3. Copy the script below (copy icon, top right), paste it into the console and press **Enter**.\n"
            "4. Leave the tab open until it says **Done**. `leetcode_export.json` is downloaded.\n"
            "5. Upload that file here and click **Import file**.\n\n"
            "The same script is in `leetcode-weakness-tracker/tools/export_leetcode_history.js` "
            "if you want to read it first. Only paste code you trust into the console."
        )
        with st.expander("Show the export script"):
            st.code(browser_import.export_script(), language="javascript")

        uploaded_export = st.file_uploader("leetcode_export.json", type=["json"], key="browser_export_file")

        # Check the file as soon as it is chosen, so problems show up before clicking Import.
        parsed_export = None
        if uploaded_export is not None:
            try:
                parsed_export = browser_import.parse_export(uploaded_export.getvalue())
                n_rows = len(parsed_export["rows"])
                n_probs = len({r["slug"] for r in parsed_export["rows"]})
                if n_rows == 0:
                    st.warning("This file is valid but contains no submissions. Did the script finish?")
                    parsed_export = None
                elif parsed_export["complete"]:
                    st.success(f"Valid export: {n_rows} submissions across {n_probs} problems.")
                else:
                    st.warning(
                        f"Partial export: {n_rows} submissions across {n_probs} problems. The script "
                        "stopped early, but you can import this and run it again later."
                    )
            except browser_import.ExportFileError as err:
                st.error(f"This file can't be imported: {err}")

        if st.button("Import file", disabled=parsed_export is None):
            st.session_state.pop("browser_import_result", None)
            import_bar = st.progress(0, text="Starting import... 0%")

            def on_import_progress(phase: str, done: int, total: int | None, message: str) -> None:
                pct = min(max(int(100 * done / total), 0), 100) if total else 0
                import_bar.progress(pct, text=f"{message} {pct}%")

            try:
                report = sync_service.import_browser_export(parsed_export, progress_cb=on_import_progress)
                import_bar.progress(100, text="Import complete. 100%")
                st.session_state["last_sync_report"] = report
                st.session_state["browser_import_result"] = ("ok", report)
            except Exception as exc:  # show the real reason, never just the type name
                import traceback

                traceback.print_exc()
                import_bar.progress(100, text="Import failed.")
                st.session_state["browser_import_result"] = ("error", f"{type(exc).__name__}: {exc}")
                st.exception(exc)

        result = st.session_state.get("browser_import_result")
        if result is not None:
            kind, payload = result
            if kind == "ok":
                st.success(
                    f"Imported {payload['new_submissions']} new submissions "
                    f"({payload['total_submissions']} stored in total), "
                    f"{payload['attempts_inserted']} attempts added. "
                    "Open **Submission insights** or **Dashboard** to see your results."
                )
            else:
                st.error(f"Import failed: {payload}")

    # 6. Report display
    if "last_sync_report" in st.session_state:
        rep = st.session_state["last_sync_report"]
        if rep.get("total_submissions", 0) == 0:
            st.info("No submissions found on this account yet.")
        else:
            st.success(
                f"Sync finished ({rep['mode']} mode): "
                f"{rep['new_submissions']} new submissions, "
                f"{rep['attempts_inserted']} attempts added, "
                f"{rep['attempts_updated']} updated, "
                f"{rep['attempts_removed']} removed, "
                f"{rep['problems_created']} problems created."
            )

        if rep.get("stopped_early"):
            st.warning(f"Sync stopped early: {rep['stopped_early']}")

        if rep.get("skipped_no_metadata"):
            with st.expander("Problems skipped"):
                for s in rep["skipped_no_metadata"]:
                    st.write(f"- `{s}`: problem details could not be loaded; will be retried on next sync")

        if rep.get("warnings"):
            with st.expander("Warnings"):
                for w in rep["warnings"]:
                    st.write(f"- {w}")

        st.caption(f"Download method used: {rep.get('method', 'rest')}")

    st.markdown("---")

    # Render sync status now that any sync / import on this run has finished
    fresh = db.get_sync_stats()
    with stats_slot.container():
        c1, c2, c3 = st.columns(3)
        c1.metric("Submissions stored", fresh["submissions"])
        c2.metric("Synced attempts", fresh["synced_attempts"])
        c3.metric("Problems known", fresh["catalog_problems"])
        st.caption(
            f"Last sync: {fresh['last_sync_at'] or 'Never'} | "
            f"Last full sync: {fresh['last_full_sync_at'] or 'Never'}"
        )

    # 7. Start over (advanced)
    with st.expander("Start over (advanced)"):
        confirm_resync = st.checkbox(
            "I understand this deletes only my synced attempts and downloads everything again. "
            "Manual and CSV attempts are kept."
        )
        if st.button("Re-sync everything from scratch"):
            if not confirm_resync:
                st.warning("Please tick the confirmation checkbox to start over.")
            else:
                progress_bar = st.progress(0)
                progress_text = st.empty()

                def on_rebuild_progress(phase: str, done: int, total: int | None, message: str):
                    progress_text.text(f"[{phase}] {message}")
                    if total and total > 0:
                        progress_bar.progress(min(max(done / total, 0.0), 1.0))

                try:
                    report = sync_service.rebuild_from_scratch(progress_cb=on_rebuild_progress)
                    st.session_state["last_sync_report"] = report
                    st.success("Re-sync finished successfully.")
                    st.rerun()
                except leetcode_client.LeetCodeError as le:
                    st.error(str(le))
                except Exception as exc:
                    st.error(f"Something unexpected went wrong: {type(exc).__name__}")

    # 8. How outcomes are estimated explanation
    st.markdown("---")
    st.info(
        "**How outcomes are estimated:**\n\n"
        "- **Solved cleanly**: Practice session has an accepted submission and no wrong tries.\n"
        "- **Solved, but struggled**: Practice session has an accepted submission and 1 to 3 wrong tries.\n"
        "- **Needed a hint or solution**: Practice session has an accepted submission and more than 3 wrong tries.\n"
        "- **Could not solve**: Practice session has no accepted submission.\n\n"
        "LeetCode does not record time taken, so synced attempts use wrong tries as the effort signal."
    )


def page_revision_queue(today: datetime.date) -> None:
    """Render problems due for spaced repetition revision."""
    st.header("Revision queue")

    attempts_df = db.get_attempts_df()
    if attempts_df.empty:
        st.info("No problems tracked yet. Log your first attempt to start building your revision queue.")
        return

    table = scheduler.build_revision_table(attempts_df, today)
    if table.empty:
        st.info("No problems found in the database.")
        return

    # Section 1: Due now (Overdue or Due today)
    due_now_df = table[table["status"].isin(["Overdue", "Due today"])].copy()

    st.subheader("Due now")

    if due_now_df.empty:
        st.success("Nothing due today. Nice work.")
    else:
        # Calculate weakness priority per problem: highest score among problem's tags
        tag_table = analysis.build_tag_table(attempts_df, today)
        tag_scores = {
            r["tag"]: (r["score"] if pd.notna(r["score"]) else 0.0)
            for _, r in tag_table.iterrows()
        }

        def get_priority(tags_list: Any) -> float:
            if not isinstance(tags_list, list) or not tags_list:
                return 0.0
            return max([tag_scores.get(t, 0.0) for t in tags_list], default=0.0)

        due_now_df["priority"] = due_now_df["tags"].apply(get_priority)

        # Sort priority desc, days_overdue desc, title asc
        due_now_df.sort_values(
            by=["priority", "days_overdue", "title"],
            ascending=[False, False, True],
            inplace=True,
        )

        show_limit = st.selectbox(
            "Problems to show today",
            REVISION_SHOW_OPTIONS,
            index=1,  # default 10
        )

        total_due = len(due_now_df)
        shown_df = due_now_df.head(show_limit)

        for _, row in shown_df.iterrows():
            prob_id = row["problem_id"]
            num_str = f"#{row['number']}. " if pd.notna(row["number"]) and row["number"] else ""
            header_label = (
                f"{num_str}{row['title']} ({row['difficulty']}) - {row['status']}"
            )

            with st.expander(header_label):
                tags_str = ", ".join(row["tags"]) if isinstance(row["tags"], list) else str(row["tags"])
                st.write(f"**Tags:** {tags_str}")
                st.write(f"**Stage:** {row['stage']} (Stage interval: {scheduler.INTERVALS_DAYS[row['stage']]} days)")
                st.write(f"**Due date:** {row['due_date'].isoformat()}")
                if row["days_overdue"] > 0:
                    st.write(f"**Days overdue:** {row['days_overdue']}")

                if row.get("url"):
                    st.markdown(f"[Open problem on LeetCode]({row['url']})")

                st.markdown("##### Log revision attempt")
                with st.form(key=f"rev_form_{prob_id}"):
                    rev_time = st.number_input(
                        "Time taken (minutes)",
                        min_value=1,
                        max_value=600,
                        value=20,
                        step=1,
                        key=f"rev_time_{prob_id}",
                    )

                    btn_c1, btn_c2, btn_c3, btn_c4 = st.columns(4)
                    btn_clean = btn_c1.form_submit_button("Solved cleanly")
                    btn_struggle = btn_c2.form_submit_button("Solved, but struggled")
                    btn_hint = btn_c3.form_submit_button("Needed a hint or solution")
                    btn_failed = btn_c4.form_submit_button("Could not solve")

                    chosen_outcome = None
                    if btn_clean:
                        chosen_outcome = "solved_clean"
                    elif btn_struggle:
                        chosen_outcome = "solved_with_struggle"
                    elif btn_hint:
                        chosen_outcome = "needed_hint"
                    elif btn_failed:
                        chosen_outcome = "failed"

                    if chosen_outcome:
                        attempt_payload = {
                            "number": row["number"],
                            "title": row["title"],
                            "difficulty": row["difficulty"],
                            "url": row["url"],
                            "tags": row["tags"],
                            "attempted_on": today,
                            "time_minutes": rev_time,
                            "outcome": chosen_outcome,
                            "notes": f"Revision from queue ({OUTCOME_KEY_TO_LABEL[chosen_outcome]}).",
                        }
                        cleaned, errors = clean_attempt_input(
                            attempt_payload, today=today, require_time=True
                        )
                        if not errors:
                            db.add_attempt(cleaned, source="manual")
                            st.rerun()

        if total_due > show_limit:
            st.caption(
                f"Showing {show_limit} of {total_due} due problems, weakest topics first."
            )

    st.markdown("---")

    # Section 2: Coming up in the next 7 days
    st.subheader("Coming up in the next 7 days")
    next_week = today + datetime.timedelta(days=7)
    upcoming_7_days = table[
        (table["status"] == "Upcoming") & (table["due_date"] <= next_week)
    ].copy()

    if upcoming_7_days.empty:
        st.write("No upcoming revisions in the next 7 days.")
    else:
        display_upcoming = upcoming_7_days[
            ["title", "difficulty", "due_date", "stage"]
        ].rename(
            columns={
                "title": "Title",
                "difficulty": "Difficulty",
                "due_date": "Due date",
                "stage": "Stage",
            }
        )
        st.dataframe(display_upcoming, hide_index=True, width="stretch")


def page_history() -> None:
    """Render the chronological history of attempts and deletion controls."""
    st.header("History")

    attempts_df = db.get_attempts_df()
    if attempts_df.empty:
        st.info("No attempts logged yet.")
        return

    # Extract filter options
    all_tags: set[str] = set()
    for tags_list in attempts_df["tags"]:
        all_tags.update(tags_list)
    sorted_tags = sorted(all_tags)

    outcomes_available = [
        "Solved cleanly",
        "Solved, but struggled",
        "Needed a hint or solution",
        "Could not solve",
    ]
    difficulties_available = ["Easy", "Medium", "Hard"]
    sources_available = ["Manual", "CSV", "LeetCode sync"]

    col_f1, col_f2, col_f3, col_f4 = st.columns(4)
    with col_f1:
        filter_tags = st.multiselect("Filter by tag", sorted_tags)
    with col_f2:
        filter_outcomes = st.multiselect("Filter by outcome", outcomes_available)
    with col_f3:
        filter_diff = st.multiselect("Filter by difficulty", difficulties_available)
    with col_f4:
        filter_source = st.multiselect("Filter by source", sources_available)

    # Apply filters
    filtered_df = attempts_df.copy()

    if filter_tags:
        filtered_df = filtered_df[
            filtered_df["tags"].apply(lambda ts: any(t in filter_tags for t in ts))
        ]

    if filter_outcomes:
        selected_outcome_keys = [
            OUTCOME_LABEL_TO_KEY[o.lower()] for o in filter_outcomes
        ]
        filtered_df = filtered_df[filtered_df["outcome"].isin(selected_outcome_keys)]

    if filter_diff:
        filtered_df = filtered_df[filtered_df["difficulty"].isin(filter_diff)]

    if filter_source:
        selected_source_keys = [SOURCE_LABEL_TO_KEY[s] for s in filter_source]
        filtered_df = filtered_df[filtered_df["source"].isin(selected_source_keys)]

    # Display table newest first
    display_rows = []
    for _, r in filtered_df.iterrows():
        tags_display = ", ".join(r["tags"]) if isinstance(r["tags"], list) else str(r["tags"])
        outcome_display = OUTCOME_KEY_TO_LABEL.get(r["outcome"], r["outcome"])
        num_display = r["number"] if pd.notna(r["number"]) else ""
        time_display = "-" if pd.isna(r["time_minutes"]) else int(r["time_minutes"])
        source_display = SOURCE_KEY_TO_LABEL.get(r.get("source", "manual"), "Manual")

        display_rows.append({
            "Date": r["attempted_on"].isoformat(),
            "Number": num_display,
            "Title": r["title"],
            "Difficulty": r["difficulty"],
            "Tags": tags_display,
            "Time (min)": time_display,
            "Outcome": outcome_display,
            "Source": source_display,
            "Notes": r["notes"] or "",
        })

    if not display_rows:
        st.info("No attempts match the selected filters.")
    else:
        st.dataframe(pd.DataFrame(display_rows), hide_index=True, width="stretch")

    st.markdown("---")
    st.subheader("Delete an attempt")

    # Only allow deleting manual or csv attempts
    deletable_df = attempts_df[attempts_df["source"] != "leetcode_sync"]
    has_synced = (attempts_df["source"] == "leetcode_sync").any()

    if deletable_df.empty:
        st.info("No manually logged or CSV-imported attempts to delete.")
    else:
        attempt_options = {}
        for _, r in deletable_df.iterrows():
            outcome_lbl = OUTCOME_KEY_TO_LABEL.get(r["outcome"], r["outcome"])
            opt_text = f"{r['attempted_on'].isoformat()} - {r['title']} - {outcome_lbl} (ID: {r['attempt_id']})"
            attempt_options[opt_text] = r["attempt_id"]

        selected_opt = st.selectbox("Select attempt to delete", list(attempt_options.keys()))
        confirm_delete = st.checkbox("I understand this cannot be undone")

        if st.button("Delete attempt"):
            if not confirm_delete:
                st.warning("Please check the confirmation box before deleting.")
            else:
                attempt_to_delete_id = attempt_options[selected_opt]
                db.delete_attempt(attempt_to_delete_id)
                st.success("Attempt deleted.")
                st.rerun()

    if has_synced:
        st.caption(
            "Synced attempts come from LeetCode and would return on the next sync. "
            "Use 'Re-sync everything from scratch' on the Sync page to rebuild them."
        )


def page_import_export(today: datetime.date) -> None:
    """Render CSV import, CSV export, template download, and sample data loader."""
    st.header("Import and Export")

    counts = db.count_rows()

    # Section 1: Load sample data
    st.subheader("Load sample data")
    if counts["attempts"] == 0:
        if st.button("Load sample data"):
            samples = sample_data.get_sample_attempts(today=today)
            for sample in samples:
                cleaned, errors = clean_attempt_input(sample, today=today, require_time=True)
                if not errors:
                    db.add_attempt(cleaned, source="manual")
            st.success(f"Successfully loaded {len(samples)} sample attempts.")
            st.rerun()
    else:
        st.info("Sample data can only be loaded into an empty database.")
        st.button("Load sample data", disabled=True)

    st.markdown("---")

    # Section 2: CSV Template Download
    st.subheader("CSV Template")
    template_buffer = io.StringIO()
    template_writer = csv.writer(template_buffer)
    template_writer.writerow([
        "title",
        "difficulty",
        "tags",
        "date",
        "time_minutes",
        "outcome",
        "number",
        "url",
        "notes",
        "wrong_tries",
    ])
    template_writer.writerow([
        "Two Sum",
        "Easy",
        "array|hash table",
        today.isoformat(),
        25,
        "Solved cleanly",
        1,
        "https://leetcode.com/problems/two-sum/",
        "First attempt with hash map",
        0,
    ])
    st.download_button(
        label="Download CSV template",
        data=template_buffer.getvalue().encode("utf-8"),
        file_name="leetcode_attempts_template.csv",
        mime="text/csv",
    )

    st.markdown("---")

    # Section 3: CSV Upload
    st.subheader("Upload attempts CSV")
    uploaded_file = st.file_uploader(
        "Choose a CSV file to import",
        type=["csv"],
        help="Upload attempts. Maximum file size 2 MB, up to 5000 rows.",
    )

    if uploaded_file is not None:
        if uploaded_file.size > 2 * 1024 * 1024:
            st.error("File size exceeds 2 MB limit.")
            return

        file_bytes = uploaded_file.read()
        try:
            content_str = file_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            st.error("Could not decode CSV file. Please ensure it is saved with UTF-8 encoding.")
            return

        lines = content_str.splitlines()
        lines = [line for line in lines if line.strip()]

        if len(lines) > 5000:
            st.error("File exceeds maximum allowed limit of 5000 rows.")
            return

        if not lines:
            st.error("The uploaded CSV file is empty.")
            return

        reader = csv.reader(io.StringIO("\n".join(lines)))
        try:
            header = next(reader)
        except StopIteration:
            st.error("The uploaded CSV file is empty.")
            return

        normalized_header = [col.strip().lower() for col in header]
        required_cols = ["title", "difficulty", "tags", "date", "time_minutes", "outcome"]
        missing_cols = [c for c in required_cols if c not in normalized_header]
        if missing_cols:
            st.error(f"Missing required CSV columns: {', '.join(missing_cols)}")
            return

        col_index = {name: idx for idx, name in enumerate(normalized_header)}

        imported_count = 0
        duplicate_count = 0
        row_errors: list[str] = []

        # Load existing attempts to detect duplicates NULL-safely
        existing_df = db.get_attempts_df()
        existing_signatures: set[tuple[str, str, int | None, str]] = set()
        if not existing_df.empty:
            for _, r in existing_df.iterrows():
                t_val = None if pd.isna(r["time_minutes"]) else int(r["time_minutes"])
                existing_signatures.add((
                    r["title"].strip().lower(),
                    r["attempted_on"].isoformat(),
                    t_val,
                    r["outcome"],
                ))

        for line_no, row in enumerate(reader, start=2):
            if not row or not any(cell.strip() for cell in row):
                continue

            cleaned, errs = parse_csv_attempt_row(row, col_index, today=today)
            if errs or cleaned is None:
                for e in errs:
                    row_errors.append(f"Row {line_no}: {e}")
                continue

            title_key = cleaned["title"].strip().lower()
            date_key = cleaned["attempted_on"].isoformat()
            time_key = cleaned["time_minutes"]
            outcome_key = cleaned["outcome"]
            signature = (title_key, date_key, time_key, outcome_key)

            if signature in existing_signatures:
                duplicate_count += 1
                continue

            try:
                db.add_attempt(cleaned, source="csv")
                existing_signatures.add(signature)
                imported_count += 1
            except ValueError as ve:
                row_errors.append(f"Row {line_no}: {str(ve)}")

        st.info(
            f"Imported {imported_count} attempts, skipped {duplicate_count} duplicates, "
            f"{len(row_errors)} rows had errors."
        )

        if row_errors:
            with st.expander("Show row errors"):
                for err_line in row_errors:
                    st.write(err_line)

    st.markdown("---")

    # Section 4: Export all attempts
    st.subheader("Export all attempts")
    export_df = db.get_attempts_df()
    if export_df.empty:
        st.info("No attempts available to export.")
    else:
        export_buffer = io.StringIO()
        export_writer = csv.writer(export_buffer)
        export_writer.writerow([
            "title",
            "difficulty",
            "tags",
            "date",
            "time_minutes",
            "outcome",
            "number",
            "url",
            "notes",
            "wrong_tries",
        ])

        for _, r in export_df.iterrows():
            tags_str = "|".join(r["tags"]) if isinstance(r["tags"], list) else str(r["tags"])
            outcome_label = OUTCOME_KEY_TO_LABEL.get(r["outcome"], r["outcome"])
            time_str = "" if pd.isna(r["time_minutes"]) else int(r["time_minutes"])
            wrong_str = "" if pd.isna(r["wrong_tries"]) else int(r["wrong_tries"])

            export_writer.writerow([
                r["title"],
                r["difficulty"],
                tags_str,
                r["attempted_on"].isoformat(),
                time_str,
                outcome_label,
                r["number"] if pd.notna(r["number"]) else "",
                r["url"] or "",
                r["notes"] or "",
                wrong_str,
            ])

        st.download_button(
            label="Download all attempts as CSV",
            data=export_buffer.getvalue().encode("utf-8"),
            file_name=f"leetcode_attempts_export_{today.isoformat()}.csv",
            mime="text/csv",
        )


def main() -> None:
    """Main application routing."""
    today = get_current_date()
    current_page = render_sidebar()

    if current_page == "Dashboard":
        page_dashboard(today)
    elif current_page == "Submission insights":
        page_submission_insights()
    elif current_page == "Log an attempt":
        page_log_attempt(today)
    elif current_page == "Sync from LeetCode":
        page_sync_leetcode()
    elif current_page == "Revision queue":
        page_revision_queue(today)
    elif current_page == "History":
        page_history()
    elif current_page == "Import and Export":
        page_import_export(today)


if __name__ == "__main__":
    main()
