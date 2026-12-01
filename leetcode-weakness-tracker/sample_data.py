"""Sample LeetCode attempts for onboarding and testing."""

from __future__ import annotations

import datetime
from typing import Any

from sync_logic import normalize_tags


def get_sample_attempts(today: datetime.date | None = None) -> list[dict[str, Any]]:
    """Generate approximately 25 realistic attempts spread over the last 60 days.

    Uses realistic LeetCode problems and tags with a variety of outcomes so
    the dashboard, weakness scoring, and spaced repetition queues immediately
    display meaningful data.
    """
    if today is None:
        today = datetime.date.today()

    return [
        # Dynamic Programming (struggles & fails -> Weak topic)
        {
            "number": 72,
            "title": "Edit Distance",
            "difficulty": "Hard",
            "url": "https://leetcode.com/problems/edit-distance/",
            "tags": ["dynamic programming", "string"],
            "attempted_on": today - datetime.timedelta(days=45),
            "time_minutes": 65,
            "outcome": "failed",
            "notes": "Struggled with the 2D DP state transitions.",
        },
        {
            "number": 322,
            "title": "Coin Change",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/coin-change/",
            "tags": ["dynamic programming", "breadth-first search"],
            "attempted_on": today - datetime.timedelta(days=35),
            "time_minutes": 45,
            "outcome": "needed_hint",
            "notes": "Needed a reminder for bottom-up base case initialisation.",
        },
        {
            "number": 300,
            "title": "Longest Increasing Subsequence",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/longest-increasing-subsequence/",
            "tags": ["dynamic programming", "binary search"],
            "attempted_on": today - datetime.timedelta(days=20),
            "time_minutes": 50,
            "outcome": "solved_with_struggle",
            "notes": "Solved O(n^2) DP; will need to review O(n log n) patience sorting.",
        },
        {
            "number": 70,
            "title": "Climbing Stairs",
            "difficulty": "Easy",
            "url": "https://leetcode.com/problems/climbing-stairs/",
            "tags": ["dynamic programming", "math"],
            "attempted_on": today - datetime.timedelta(days=12),
            "time_minutes": 10,
            "outcome": "solved_clean",
            "notes": "Simple Fibonacci recurrence.",
        },
        # Array & Two Pointers (clean fast solves -> Strong topic)
        {
            "number": 1,
            "title": "Two Sum",
            "difficulty": "Easy",
            "url": "https://leetcode.com/problems/two-sum/",
            "tags": ["array", "hash table"],
            "attempted_on": today - datetime.timedelta(days=50),
            "time_minutes": 8,
            "outcome": "solved_clean",
            "notes": "Standard hash map lookup.",
        },
        {
            "number": 1,
            "title": "Two Sum",
            "difficulty": "Easy",
            "url": "https://leetcode.com/problems/two-sum/",
            "tags": ["array", "hash table"],
            "attempted_on": today - datetime.timedelta(days=47),
            "time_minutes": 5,
            "outcome": "solved_clean",
            "notes": "Revision 1: Solved cleanly in 5 minutes.",
        },
        {
            "number": 15,
            "title": "3Sum",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/3sum/",
            "tags": ["array", "two pointers", "sorting"],
            "attempted_on": today - datetime.timedelta(days=15),
            "time_minutes": 25,
            "outcome": "solved_clean",
            "notes": "Sorted array, avoided duplicates with while loops.",
        },
        {
            "number": 11,
            "title": "Container With Most Water",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/container-with-most-water/",
            "tags": ["array", "two pointers", "greedy"],
            "attempted_on": today - datetime.timedelta(days=8),
            "time_minutes": 18,
            "outcome": "solved_clean",
            "notes": "Two pointers moving inward based on height.",
        },
        # Sliding Window (mixed performance -> Okay topic)
        {
            "number": 3,
            "title": "Longest Substring Without Repeating Characters",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/longest-substring-without-repeating-characters/",
            "tags": ["hash table", "string", "sliding window"],
            "attempted_on": today - datetime.timedelta(days=28),
            "time_minutes": 35,
            "outcome": "solved_with_struggle",
            "notes": "Made an off-by-one error updating the window left pointer.",
        },
        {
            "number": 76,
            "title": "Minimum Window Substring",
            "difficulty": "Hard",
            "url": "https://leetcode.com/problems/minimum-window-substring/",
            "tags": ["hash table", "string", "sliding window"],
            "attempted_on": today - datetime.timedelta(days=22),
            "time_minutes": 60,
            "outcome": "needed_hint",
            "notes": "Needed hint on tracking match count to avoid rechecking dict.",
        },
        {
            "number": 209,
            "title": "Minimum Size Subarray Sum",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/minimum-size-subarray-sum/",
            "tags": ["array", "binary search", "sliding window"],
            "attempted_on": today - datetime.timedelta(days=5),
            "time_minutes": 22,
            "outcome": "solved_clean",
            "notes": "Clean expandable/contractible window.",
        },
        # Binary Search (good performance)
        {
            "number": 704,
            "title": "Binary Search",
            "difficulty": "Easy",
            "url": "https://leetcode.com/problems/binary-search/",
            "tags": ["array", "binary search"],
            "attempted_on": today - datetime.timedelta(days=30),
            "time_minutes": 6,
            "outcome": "solved_clean",
            "notes": "Iterative standard binary search.",
        },
        {
            "number": 33,
            "title": "Search in Rotated Sorted Array",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/search-in-rotated-sorted-array/",
            "tags": ["array", "binary search"],
            "attempted_on": today - datetime.timedelta(days=16),
            "time_minutes": 32,
            "outcome": "solved_with_struggle",
            "notes": "Took time deciding which half was monotonically ordered.",
        },
        {
            "number": 153,
            "title": "Find Minimum in Rotated Sorted Array",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/find-minimum-in-rotated-sorted-array/",
            "tags": ["array", "binary search"],
            "attempted_on": today - datetime.timedelta(days=2),
            "time_minutes": 15,
            "outcome": "solved_clean",
            "notes": "Compared mid with right pointer.",
        },
        # Tree (solid performance)
        {
            "number": 104,
            "title": "Maximum Depth of Binary Tree",
            "difficulty": "Easy",
            "url": "https://leetcode.com/problems/maximum-depth-of-binary-tree/",
            "tags": ["tree", "binary tree", "dfs"],
            "attempted_on": today - datetime.timedelta(days=40),
            "time_minutes": 7,
            "outcome": "solved_clean",
            "notes": "Simple recursion.",
        },
        {
            "number": 226,
            "title": "Invert Binary Tree",
            "difficulty": "Easy",
            "url": "https://leetcode.com/problems/invert-binary-tree/",
            "tags": ["tree", "binary tree", "dfs"],
            "attempted_on": today - datetime.timedelta(days=25),
            "time_minutes": 8,
            "outcome": "solved_clean",
            "notes": "Postorder swap left and right.",
        },
        {
            "number": 102,
            "title": "Binary Tree Level Order Traversal",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/binary-tree-level-order-traversal/",
            "tags": ["tree", "binary tree", "bfs"],
            "attempted_on": today - datetime.timedelta(days=14),
            "time_minutes": 20,
            "outcome": "solved_clean",
            "notes": "Queue with level size snapshot.",
        },
        # Linked List (moderate)
        {
            "number": 206,
            "title": "Reverse Linked List",
            "difficulty": "Easy",
            "url": "https://leetcode.com/problems/reverse-linked-list/",
            "tags": ["linked list", "recursion"],
            "attempted_on": today - datetime.timedelta(days=38),
            "time_minutes": 12,
            "outcome": "solved_clean",
            "notes": "Iterative three-pointer swap.",
        },
        {
            "number": 141,
            "title": "Linked List Cycle",
            "difficulty": "Easy",
            "url": "https://leetcode.com/problems/linked-list-cycle/",
            "tags": ["hash table", "linked list", "two pointers"],
            "attempted_on": today - datetime.timedelta(days=32),
            "time_minutes": 10,
            "outcome": "solved_clean",
            "notes": "Fast and slow pointer Floyd's cycle detection.",
        },
        {
            "number": 21,
            "title": "Merge Two Sorted Lists",
            "difficulty": "Easy",
            "url": "https://leetcode.com/problems/merge-two-sorted-lists/",
            "tags": ["linked list", "recursion"],
            "attempted_on": today - datetime.timedelta(days=4),
            "time_minutes": 11,
            "outcome": "solved_clean",
            "notes": "Dummy head pointer.",
        },
        # Graph (needs more practice)
        {
            "number": 200,
            "title": "Number of Islands",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/number-of-islands/",
            "tags": ["array", "dfs", "bfs", "matrix"],
            "attempted_on": today - datetime.timedelta(days=24),
            "time_minutes": 38,
            "outcome": "solved_with_struggle",
            "notes": "Visited in-place by marking '0'.",
        },
        {
            "number": 133,
            "title": "Clone Graph",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/clone-graph/",
            "tags": ["hash table", "dfs", "bfs", "graph"],
            "attempted_on": today - datetime.timedelta(days=10),
            "time_minutes": 42,
            "outcome": "needed_hint",
            "notes": "Needed hint on using hash map from original node to cloned node.",
        },
        {
            "number": 207,
            "title": "Course Schedule",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/course-schedule/",
            "tags": ["dfs", "bfs", "graph", "topological sort"],
            "attempted_on": today - datetime.timedelta(days=3),
            "time_minutes": 45,
            "outcome": "solved_with_struggle",
            "notes": "Implemented Kahn's algorithm using in-degree array.",
        },
        # Backtracking (insufficient data: only 2 attempts)
        {
            "number": 46,
            "title": "Permutations",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/permutations/",
            "tags": ["array", "backtracking"],
            "attempted_on": today - datetime.timedelta(days=18),
            "time_minutes": 28,
            "outcome": "solved_clean",
            "notes": "Backtracking with boolean used array.",
        },
        {
            "number": 78,
            "title": "Subsets",
            "difficulty": "Medium",
            "url": "https://leetcode.com/problems/subsets/",
            "tags": ["array", "backtracking"],
            "attempted_on": today - datetime.timedelta(days=7),
            "time_minutes": 20,
            "outcome": "solved_clean",
            "notes": "Cascade / backtrack approach.",
        },
        # Stack (only 1 attempt -> insufficient data)
        {
            "number": 20,
            "title": "Valid Parentheses",
            "difficulty": "Easy",
            "url": "https://leetcode.com/problems/valid-parentheses/",
            "tags": ["string", "stack"],
            "attempted_on": today - datetime.timedelta(days=1),
            "time_minutes": 9,
            "outcome": "solved_clean",
            "notes": "Standard stack matching closing brackets.",
        },
    ]


SAMPLE_ATTEMPTS = get_sample_attempts()


# (slug, title, difficulty, tags, verdicts in order) — example history for the
# Submission insights page. Never written to the database.
_SAMPLE_SUBMISSION_HISTORY: list[tuple[str, str, str, list[str], list[str]]] = [
    # Dynamic programming: mostly wrong answers, one unsolved -> Weak
    ("climbing-stairs", "Climbing Stairs", "Easy", ["dynamic programming", "math"], ["Wrong Answer", "Accepted"]),
    ("house-robber", "House Robber", "Medium", ["array", "dynamic programming"], ["Wrong Answer", "Wrong Answer", "Accepted"]),
    ("coin-change", "Coin Change", "Medium", ["dynamic programming", "breadth-first search"], ["Wrong Answer", "Time Limit Exceeded", "Wrong Answer", "Accepted"]),
    ("longest-increasing-subsequence", "Longest Increasing Subsequence", "Medium", ["array", "binary search", "dynamic programming"], ["Time Limit Exceeded", "Accepted"]),
    ("edit-distance", "Edit Distance", "Hard", ["string", "dynamic programming"], ["Wrong Answer", "Wrong Answer", "Wrong Answer"]),
    ("word-break", "Word Break", "Medium", ["hash table", "string", "dynamic programming"], ["Wrong Answer", "Accepted"]),
    # Graphs: correct logic but too slow -> TLE is the main issue
    ("number-of-islands", "Number of Islands", "Medium", ["depth-first search", "breadth-first search", "matrix"], ["Accepted"]),
    ("course-schedule", "Course Schedule", "Medium", ["depth-first search", "breadth-first search", "graph"], ["Time Limit Exceeded", "Accepted"]),
    ("network-delay-time", "Network Delay Time", "Medium", ["breadth-first search", "graph", "heap (priority queue)"], ["Time Limit Exceeded", "Time Limit Exceeded", "Accepted"]),
    ("word-ladder", "Word Ladder", "Hard", ["hash table", "string", "breadth-first search"], ["Time Limit Exceeded", "Wrong Answer", "Accepted"]),
    ("clone-graph", "Clone Graph", "Medium", ["hash table", "depth-first search", "graph"], ["Accepted"]),
    # Binary search: off-by-one crashes
    ("binary-search", "Binary Search", "Easy", ["array", "binary search"], ["Runtime Error", "Accepted"]),
    ("search-in-rotated-sorted-array", "Search in Rotated Sorted Array", "Medium", ["array", "binary search"], ["Runtime Error", "Wrong Answer", "Accepted"]),
    ("find-minimum-in-rotated-sorted-array", "Find Minimum in Rotated Sorted Array", "Medium", ["array", "binary search"], ["Accepted"]),
    ("koko-eating-bananas", "Koko Eating Bananas", "Medium", ["array", "binary search"], ["Runtime Error", "Accepted"]),
    # Arrays / hash tables / strings: mostly first try -> Strong
    ("two-sum", "Two Sum", "Easy", ["array", "hash table"], ["Accepted", "Accepted"]),
    ("contains-duplicate", "Contains Duplicate", "Easy", ["array", "hash table"], ["Compile Error", "Accepted"]),
    ("valid-anagram", "Valid Anagram", "Easy", ["hash table", "string"], ["Accepted"]),
    ("group-anagrams", "Group Anagrams", "Medium", ["array", "hash table", "string"], ["Accepted"]),
    ("top-k-frequent-elements", "Top K Frequent Elements", "Medium", ["array", "hash table", "heap (priority queue)"], ["Accepted"]),
    ("product-of-array-except-self", "Product of Array Except Self", "Medium", ["array"], ["Wrong Answer", "Accepted"]),
    ("longest-substring-without-repeating-characters", "Longest Substring Without Repeating Characters", "Medium", ["hash table", "string", "sliding window"], ["Accepted"]),
    ("valid-palindrome", "Valid Palindrome", "Easy", ["two pointers", "string"], ["Accepted"]),
    ("3sum", "3Sum", "Medium", ["array", "two pointers"], ["Time Limit Exceeded", "Accepted"]),
    ("container-with-most-water", "Container With Most Water", "Medium", ["array", "two pointers"], ["Accepted"]),
]


def get_sample_submissions(
    today: datetime.date | None = None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Return (submissions, catalog) shaped like synced LeetCode data, for previewing
    the Submission insights page before a real sync. Nothing is saved to the database.
    """
    if today is None:
        today = datetime.date.today()
    start = datetime.datetime.combine(today - datetime.timedelta(days=40), datetime.time(18, 0))

    submissions: list[dict[str, Any]] = []
    catalog: dict[str, dict[str, Any]] = {}
    sub_id = 1
    for number, (slug, title, difficulty, tags, verdicts) in enumerate(_SAMPLE_SUBMISSION_HISTORY, start=1):
        catalog[slug] = {
            "number": number,
            "title": title,
            "difficulty": difficulty,
            "tags": normalize_tags([{"name": t} for t in tags]),
        }
        day_start = start + datetime.timedelta(days=number)
        for k, verdict in enumerate(verdicts):
            ts = int((day_start + datetime.timedelta(minutes=10 * k)).timestamp())
            submissions.append({"id": sub_id, "slug": slug, "status": verdict, "ts": ts})
            sub_id += 1
    return submissions, catalog
