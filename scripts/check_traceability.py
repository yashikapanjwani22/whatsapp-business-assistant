"""Check that BRD → FRD → user stories → test cases are consistent.

Run:  python scripts/check_traceability.py   (also run by the test suite)
"""

from __future__ import annotations

import re
import sys

from stories import BRD_MD, FRD_MD, parse_stories, requirement_ids, traceability_matrix

TC_RANGE_RE = re.compile(r"TC-(\d+)\.(\d+)(?:–\d+\.(\d+))?")


def problems() -> list[str]:
    errors: list[str] = []
    _, stories = parse_stories()
    by_number = {s.number: s for s in stories}
    brs = {r for r in requirement_ids(BRD_MD) if r.startswith("BR-")}
    frs = {r for r in requirement_ids(FRD_MD) if r.startswith("FR-")}

    if sorted(by_number) != list(range(1, len(stories) + 1)):
        errors.append("story numbers must run 1..N without gaps")
    for s in stories:
        if not s.text or not s.criteria or not s.priority:
            errors.append(f"US-{s.number}: missing story text, criteria or metadata")
        errors += [f"US-{s.number}: unknown {b}" for b in s.brs if b not in brs]
        errors += [f"US-{s.number}: unknown {f}" for f in s.frs if f not in frs]

    covered = {f for s in stories for f in s.frs}
    errors += [f"{f} is not covered by any story" for f in sorted(frs - covered)]

    matrix = traceability_matrix()
    errors += [f"{b} missing from the traceability matrix" for b in sorted(brs - set(matrix))]
    for br, (_, story_refs, tcs) in matrix.items():
        for ref in story_refs:
            number = int(ref.removeprefix("US-"))
            story = by_number.get(number)
            if story is None:
                errors.append(f"{br}: matrix lists unknown {ref}")
            elif br not in story.brs:
                errors.append(f"{br}: {ref} is listed but the story doesn't trace to {br}")
        for m in TC_RANGE_RE.finditer(tcs):
            number, first, last = int(m.group(1)), int(m.group(2)), m.group(3)
            story = by_number.get(number)
            end = int(last) if last else first
            if story is None or first != 1 or end != len(story.criteria):
                have = len(story.criteria) if story else 0
                errors.append(f"{br}: {m.group(0)} doesn't match US-{number}'s {have} criteria")
    return errors


def main() -> int:
    errors = problems()
    for e in errors:
        print("ERROR:", e)
    if not errors:
        print("traceability OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
