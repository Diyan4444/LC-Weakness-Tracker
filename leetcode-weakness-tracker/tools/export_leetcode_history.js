// LeetCode Weakness Tracker - export your own submission history from your browser.
//
// HOW TO USE
//   1. Log in to https://leetcode.com and stay on any leetcode.com page.
//   2. Press F12, open the "Console" tab, paste this whole script, press Enter.
//      (Chrome/Edge may ask you to type "allow pasting" first.)
//   3. Keep the tab open. When it finishes, leetcode_export.json is downloaded.
//      If something goes wrong part-way, the file is still downloaded with what was collected.
//   4. In the app: Sync from LeetCode -> Import from your browser -> upload the file.
//
// WHAT IT DOES
//   - Reads only YOUR submissions (id, problem, verdict, time). Never your code.
//   - Reads each problem's number, title, difficulty and topic tags.
//   - Talks only to leetcode.com, waits between requests, and sends nothing anywhere else.
//     The file is saved to your own Downloads folder.
//
// HOW IT COLLECTS
//   Phase 1: the quick recent-submissions list (20 per request). LeetCode stops serving this
//            list after a few hundred pages or when you go too fast.
//   Phase 2: if phase 1 did not reach the end, it lists every problem you attempted and reads
//            each problem's own submission history, skipping problems already complete.
//   Phase 3: problem details (tags) for any problem still missing them.
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const log = (msg) => console.log(`[LC export] ${msg}`);
  if (location.hostname !== "leetcode.com") {
    console.error("Run this on a https://leetcode.com page while logged in.");
    return;
  }

  const csrf = (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || "";
  const byId = new Map(); // submission id -> {id, slug, status, ts}
  const problems = {}; // slug -> question details
  const notes = [];
  let complete = false;

  function addSubmission(id, slug, status, ts) {
    if (!id || !slug || !status) return;
    if (String(status).toLowerCase() === "pending") return;
    byId.set(String(id), { id: Number(id), slug, status, ts: Number(ts) });
  }

  // Retries rate limits (429), server errors (5xx) and LeetCode's "too many requests" 403s.
  async function getJson(url, options = {}, label = url, waits = [15000, 30000, 60000, 120000]) {
    for (let attempt = 0; ; attempt++) {
      const res = await fetch(url, { credentials: "include", ...options });
      if (res.ok) return res.json();
      const retriable = res.status === 403 || res.status === 429 || res.status >= 500;
      if (!retriable || attempt >= waits.length) {
        throw new Error(`HTTP ${res.status} for ${label}`);
      }
      log(`LeetCode said HTTP ${res.status}; pausing ${waits[attempt] / 1000}s before retrying...`);
      await sleep(waits[attempt]);
    }
  }

  async function graphql(query, variables, label) {
    const data = await getJson(
      "/graphql/",
      {
        method: "POST",
        headers: { "Content-Type": "application/json", "x-csrftoken": csrf },
        body: JSON.stringify({ query, variables }),
      },
      label
    );
    if (data.errors && data.errors.length) {
      throw new Error(`GraphQL error for ${label}: ${data.errors[0].message}`);
    }
    return data.data;
  }

  function save() {
    const submissions = [...byId.values()];
    const payload = {
      format: "lc-weakness-tracker/v1",
      exported_at: new Date().toISOString(),
      complete,
      notes,
      submissions,
      problems,
    };
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(payload)], { type: "application/json" }));
    link.download = "leetcode_export.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    log(
      `${complete ? "Done" : "Saved PARTIAL export"}: ${submissions.length} submissions, ` +
        `${Object.keys(problems).length} problems -> leetcode_export.json`
    );
  }

  try {
    // ---- Phase 1: recent submissions list -------------------------------------------
    let reachedEnd = false;
    try {
      let offset = 0;
      let lastKey = "";
      for (;;) {
        const page = await getJson(
          `/api/submissions/?offset=${offset}&limit=20&lastkey=${encodeURIComponent(lastKey)}`,
          {},
          `submissions page at offset ${offset}`,
          [20000] // a refusal here is usually LeetCode's page limit, so retry once, then move on
        );
        const items = Array.isArray(page.submissions_dump) ? page.submissions_dump : [];
        for (const s of items) addSubmission(s.id, s.title_slug, s.status_display, s.timestamp);
        log(`Phase 1: ${byId.size} submissions...`);
        if (!page.has_next || items.length === 0) {
          reachedEnd = true;
          break;
        }
        offset += items.length;
        lastKey = page.last_key || "";
        await sleep(1500);
      }
    } catch (err) {
      log(`Phase 1 stopped (${err.message}). Switching to per-problem history.`);
      notes.push(`recent list stopped: ${err.message}`);
    }

    // ---- Phase 2: per-problem history (only if phase 1 did not reach the end) --------
    if (!reachedEnd) {
      const attempted = new Map(); // slug -> numSubmitted (or null if unknown)
      try {
        const q =
          "query userProgressQuestionList($filters: UserProgressQuestionListInput) {" +
          " userProgressQuestionList(filters: $filters) { totalNum questions {" +
          " frontendId title titleSlug difficulty numSubmitted topicTags { name slug } } } }";
        for (let skip = 0; ; skip += 50) {
          const d = await graphql(q, { filters: { skip, limit: 50 } }, "attempted problems list");
          const list = d.userProgressQuestionList;
          for (const p of list.questions) {
            attempted.set(p.titleSlug, typeof p.numSubmitted === "number" ? p.numSubmitted : null);
            const diff = String(p.difficulty || "");
            problems[p.titleSlug] = {
              questionFrontendId: p.frontendId,
              title: p.title,
              titleSlug: p.titleSlug,
              difficulty: diff.charAt(0).toUpperCase() + diff.slice(1).toLowerCase(),
              topicTags: p.topicTags,
            };
          }
          log(`Phase 2: found ${attempted.size} attempted problems...`);
          if (list.questions.length === 0 || attempted.size >= list.totalNum) break;
          await sleep(800);
        }
      } catch (err) {
        // Older query: problem list filtered by your status
        notes.push(`progress list unavailable: ${err.message}`);
        const q =
          "query problemsetQuestionList($categorySlug: String, $limit: Int, $skip: Int, " +
          "$filters: QuestionListFilterInput) { problemsetQuestionList: questionList(" +
          "categorySlug: $categorySlug limit: $limit skip: $skip filters: $filters) {" +
          " total: totalNum questions: data { titleSlug } } }";
        for (const status of ["AC", "TRIED"]) {
          for (let skip = 0; ; skip += 100) {
            const d = await graphql(
              q,
              { categorySlug: "", skip, limit: 100, filters: { status } },
              "problem list"
            );
            const qs = d.problemsetQuestionList.questions;
            for (const p of qs) if (!attempted.has(p.titleSlug)) attempted.set(p.titleSlug, null);
            if (qs.length < 100) break;
            await sleep(800);
          }
        }
        log(`Phase 2: found ${attempted.size} attempted problems...`);
      }

      const have = new Map();
      for (const s of byId.values()) have.set(s.slug, (have.get(s.slug) || 0) + 1);
      const todo = [...attempted.entries()]
        .filter(([slug, n]) => n === null || (have.get(slug) || 0) < n)
        .map(([slug]) => slug);
      log(`Phase 2: reading full history for ${todo.length} problems (others are already complete)...`);

      const subQ =
        "query submissionList($offset: Int!, $limit: Int!, $lastKey: String, $questionSlug: String!) {" +
        " submissionList(offset: $offset, limit: $limit, lastKey: $lastKey, questionSlug: $questionSlug) {" +
        " lastKey hasNext submissions { id statusDisplay timestamp } } }";
      for (let i = 0; i < todo.length; i++) {
        const slug = todo[i];
        let offset = 0;
        let lastKey = null;
        for (;;) {
          const d = await graphql(subQ, { offset, limit: 20, lastKey, questionSlug: slug }, slug);
          const list = d.submissionList;
          if (!list) break;
          for (const s of list.submissions) addSubmission(s.id, slug, s.statusDisplay, s.timestamp);
          if (!list.hasNext || list.submissions.length === 0) break;
          offset += list.submissions.length;
          lastKey = list.lastKey;
          await sleep(1000);
        }
        if ((i + 1) % 10 === 0 || i === todo.length - 1) {
          log(`Phase 2: ${i + 1}/${todo.length} problems, ${byId.size} submissions so far`);
        }
        await sleep(1000);
      }
    }

    // ---- Phase 3: details for problems still missing them -----------------------------
    const detailQ =
      "query q($titleSlug: String!) { question(titleSlug: $titleSlug) " +
      "{ questionFrontendId title titleSlug difficulty topicTags { name slug } } }";
    const slugs = [...new Set([...byId.values()].map((s) => s.slug))].filter((s) => !problems[s]);
    for (let i = 0; i < slugs.length; i++) {
      try {
        const d = await graphql(detailQ, { titleSlug: slugs[i] }, slugs[i]);
        if (d && d.question) problems[slugs[i]] = d.question;
      } catch (err) {
        log(`Skipped details for ${slugs[i]}: ${err.message}`);
      }
      if ((i + 1) % 20 === 0 || i === slugs.length - 1) {
        log(`Phase 3: problem details ${i + 1}/${slugs.length}`);
      }
      await sleep(400);
    }

    complete = true;
  } catch (err) {
    notes.push(`stopped: ${err.message}`);
    console.error(`[LC export] Stopped early: ${err.message}. Saving what was collected.`);
  } finally {
    save();
  }
})();
