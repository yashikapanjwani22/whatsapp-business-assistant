"""Parse docs/ba/user-stories.md and docs/ba/FRD.md (shared by the BA scripts and tests)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORIES_MD = ROOT / "docs" / "ba" / "user-stories.md"
FRD_MD = ROOT / "docs" / "ba" / "FRD.md"
BRD_MD = ROOT / "docs" / "ba" / "BRD.md"

EPIC_RE = re.compile(r"^## (E\d+) · (.+)$")
STORY_RE = re.compile(r"^### US-(\d+) · (.+)$")
META_RE = re.compile(
    r"^`Priority: (Must|Should|Could|Won't) · Points: (\d+) · BR: ([^·]+) · FR: ([^`]+)`$"
)
CRITERION_RE = re.compile(r"^- \*\*TC-(\d+)\.(\d+)\*\* (.+)$")
REQ_ID_RE = re.compile(r"^\| ((?:BR|FR)-\d+) \|", re.MULTILINE)
MATRIX_RE = re.compile(r"^\| (BR-\d+) \| ([^|]+) \| ([^|]+) \| ([^|]+) \|$", re.MULTILINE)


@dataclass
class Story:
    number: int
    title: str
    epic: str
    priority: str = ""
    points: int = 0
    brs: list[str] = field(default_factory=list)
    frs: list[str] = field(default_factory=list)
    text: str = ""
    criteria: list[str] = field(default_factory=list)


@dataclass
class Epic:
    key: str
    name: str
    summary: str = ""


def _ids(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(",") if part.strip()]


def parse_stories(path: Path = STORIES_MD) -> tuple[list[Epic], list[Story]]:
    epics: list[Epic] = []
    stories: list[Story] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if m := EPIC_RE.match(line):
            epics.append(Epic(m.group(1), m.group(2)))
        elif m := STORY_RE.match(line):
            stories.append(Story(int(m.group(1)), m.group(2), epics[-1].key))
        elif m := META_RE.match(line):
            s = stories[-1]
            s.priority, s.points = m.group(1), int(m.group(2))
            s.brs, s.frs = _ids(m.group(3)), _ids(m.group(4))
        elif m := CRITERION_RE.match(line):
            if int(m.group(1)) != stories[-1].number:
                raise ValueError(f"TC-{m.group(1)}.{m.group(2)} sits under US-{stories[-1].number}")
            stories[-1].criteria.append(m.group(3))
        elif line.startswith("**As ") and stories:
            stories[-1].text = line.replace("**", "")
        elif line.startswith("*") and line.endswith("*") and epics and not epics[-1].summary:
            epics[-1].summary = line.strip("*")
    return epics, stories


def requirement_ids(path: Path) -> set[str]:
    return set(REQ_ID_RE.findall(path.read_text(encoding="utf-8")))


def traceability_matrix(path: Path = FRD_MD) -> dict[str, tuple[list[str], list[str], str]]:
    """BR → (FRs, stories, test-case text) from the FRD matrix."""
    rows = {}
    for br, frs, stories, tcs in MATRIX_RE.findall(path.read_text(encoding="utf-8")):
        if frs.strip().startswith("FR-"):
            rows[br] = (_ids(frs), _ids(stories), tcs.strip())
    return rows
