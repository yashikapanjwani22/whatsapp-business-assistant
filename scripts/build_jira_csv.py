"""Build docs/ba/jira-import.csv from docs/ba/user-stories.md.

Run:  python scripts/build_jira_csv.py
Import guide: docs/ba/jira-setup.md
"""

from __future__ import annotations

import csv

from stories import ROOT, parse_stories

OUT = ROOT / "docs" / "ba" / "jira-import.csv"
PRIORITY = {"Must": "High", "Should": "Medium", "Could": "Low", "Won't": "Lowest"}
EPIC_ID_BASE = 1
STORY_ID_BASE = 100
COLUMNS = [
    "Issue ID",
    "Parent ID",
    "Issue Type",
    "Summary",
    "Description",
    "Priority",
    "Story Points",
    "Labels",
    "Labels",  # Jira takes one label per column; repeat the header for more
]


def build_rows() -> list[list[str]]:
    epics, stories = parse_stories()
    epic_ids = {e.key: str(EPIC_ID_BASE + i) for i, e in enumerate(epics)}
    rows = [
        [epic_ids[e.key], "", "Epic", f"{e.key} {e.name}", e.summary, "High", "", "prepwise", ""]
        for e in epics
    ]
    for s in stories:
        criteria = "\n".join(f"* TC-{s.number}.{i} {c}" for i, c in enumerate(s.criteria, start=1))
        description = (
            f"{s.text}\n\nAcceptance criteria:\n{criteria}\n\n"
            f"Traces to: {', '.join(s.brs)} / {', '.join(s.frs)}"
        )
        rows.append(
            [
                str(STORY_ID_BASE + s.number),
                epic_ids[s.epic],
                "Story",
                f"US-{s.number} {s.title}",
                description,
                PRIORITY[s.priority],
                str(s.points),
                "prepwise",
                s.priority.lower(),
            ]
        )
    return rows


def main() -> None:
    rows = build_rows()
    with OUT.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerows(rows)
    print(f"wrote {len(rows)} issues to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
