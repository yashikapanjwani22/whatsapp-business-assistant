"""Generate the BPMN-style swimlane diagrams in docs/ba/ as draw.io XML.

The process steps live here, once; the .drawio files are build outputs.
Run:  python scripts/build_process_maps.py
Then open each .drawio file in draw.io (desktop or app.diagrams.net) → File → Export as → PNG
into docs/ba/img/.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

OUT_DIR = Path(__file__).resolve().parents[1] / "docs" / "ba"

LANE_HEIGHT = 130
LANE_LABEL_WIDTH = 40
COLUMN_WIDTH = 175
NODE_W, NODE_H = 140, 64
EVENT = 44
GATEWAY = 70

STYLES = {
    "task": "rounded=1;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor=#444444;fontSize=11;",
    "system": "rounded=1;whiteSpace=wrap;html=1;fillColor=#e3f1e8;strokeColor=#2f6f4f;fontSize=11;",
    "pain": "rounded=1;whiteSpace=wrap;html=1;fillColor=#fbe9e2;strokeColor=#b5651d;fontSize=11;",
    "start": (
        "ellipse;whiteSpace=wrap;html=1;aspect=fixed;"
        "fillColor=#ffffff;strokeColor=#2f6f4f;fontSize=10;"
    ),
    "end": (
        "ellipse;whiteSpace=wrap;html=1;aspect=fixed;"
        "strokeWidth=3;fillColor=#ffffff;strokeColor=#444444;fontSize=10;"
    ),
    "gateway": "rhombus;whiteSpace=wrap;html=1;fillColor=#fff8dc;strokeColor=#444444;fontSize=10;",
    "lane": "swimlane;horizontal=0;startSize=40;fillColor=#f5f5f5;strokeColor=#999999;fontStyle=1;",
    "edge": "edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;fontSize=10;",
}


@dataclass(frozen=True)
class Node:
    id: str
    lane: int
    col: int
    label: str
    kind: str = "task"


@dataclass(frozen=True)
class Edge:
    src: str
    dst: str
    label: str = ""


@dataclass(frozen=True)
class Process:
    name: str
    title: str
    lanes: list[str]
    nodes: list[Node]
    edges: list[Edge]


AS_IS = Process(
    name="process-as-is",
    title="As-is: evening prep decision and leftovers (inferred from secondary evidence)",
    lanes=["Owner", "Kitchen / baker", "Counter staff"],
    nodes=[
        Node("s", 2, 0, "Shop closing", "start"),
        Node("look", 0, 1, "Look at what is left on the trays"),
        Node("g1", 2, 2, "Sellable tomorrow?", "gateway"),
        Node("keep", 2, 3, "Keep / sell at discount"),
        Node("bin", 1, 3, "Bin or staff meal (₹ lost, no record)", "pain"),
        Node("decide", 0, 4, "Decide tomorrow's quantities from memory + flat buffer", "pain"),
        Node("tell", 0, 5, "Tell baker (verbally / WhatsApp)"),
        Node("prep", 1, 6, "Prepare items next morning"),
        Node("sell", 2, 7, "Sell through the day"),
        Node("g2", 2, 8, "Sold out early?", "gateway"),
        Node("away", 2, 9, "Customers turned away (₹ lost, no record)", "pain"),
        Node("e", 0, 9, "Next decision starts from memory again", "end"),
    ],
    edges=[
        Edge("s", "look"),
        Edge("look", "g1"),
        Edge("g1", "keep", "yes"),
        Edge("g1", "bin", "no"),
        Edge("keep", "decide"),
        Edge("bin", "decide"),
        Edge("decide", "tell"),
        Edge("tell", "prep"),
        Edge("prep", "sell"),
        Edge("sell", "g2"),
        Edge("g2", "away", "yes"),
        Edge("g2", "e", "no"),
        Edge("away", "e"),
    ],
)

TO_BE = Process(
    name="process-to-be",
    title="To-be: logging, nightly recommendation, prep and weekly report",
    lanes=["Owner", "Kitchen / baker", "Counter staff", "Prepwise (system)"],
    nodes=[
        Node("s", 2, 0, "Shop closing", "start"),
        Node("log", 0, 1, "Log made, left over, sold-out time in Sheet (≤ 2 min)"),
        Node(
            "run", 3, 2, "Nightly run: ingest → checks → demand → forecast → newsvendor", "system"
        ),
        Node("g1", 3, 3, "Today's arm?", "gateway"),
        Node("list", 3, 4, "Prep list + reasons → Sheet, email, WhatsApp link", "system"),
        Node("usual", 3, 5, "'Prep as usual' notice (list kept silently)", "system"),
        Node("review", 0, 5, "Review list; override with a reason if needed"),
        Node("prep", 1, 6, "Prepare to the agreed quantities"),
        Node("sell", 2, 7, "Sell; note sold-out time"),
        Node("weekly", 3, 8, "Weekly ₹ report (waste, lost sales, items to watch)", "system"),
        Node("e", 0, 9, "Owner sees ₹ impact; next night repeats", "end"),
    ],
    edges=[
        Edge("s", "log"),
        Edge("log", "run"),
        Edge("run", "g1"),
        Edge("g1", "list", "treatment"),
        Edge("g1", "usual", "control"),
        Edge("list", "review"),
        Edge("usual", "review"),
        Edge("review", "prep"),
        Edge("prep", "sell"),
        Edge("sell", "weekly"),
        Edge("weekly", "e"),
    ],
)


def _geometry(node: Node) -> tuple[float, float, float, float]:
    if node.kind in ("start", "end"):
        w = h = EVENT
    elif node.kind == "gateway":
        w = h = GATEWAY
    else:
        w, h = NODE_W, NODE_H
    x = LANE_LABEL_WIDTH + node.col * COLUMN_WIDTH + (COLUMN_WIDTH - w) / 2
    y = node.lane * LANE_HEIGHT + (LANE_HEIGHT - h) / 2
    return x, y, w, h


def render(process: Process) -> str:
    n_cols = max(n.col for n in process.nodes) + 1
    width = LANE_LABEL_WIDTH + n_cols * COLUMN_WIDTH
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    title_style = "text;html=1;fontSize=14;fontStyle=1;align=left;"
    cells.append(
        f'<mxCell id="title" value="{escape(process.title)}" style="{title_style}" vertex="1" '
        f'parent="1"><mxGeometry x="0" y="-40" width="{width}" height="30" as="geometry"/></mxCell>'
    )
    for i, lane in enumerate(process.lanes):
        cells.append(
            f'<mxCell id="lane{i}" value="{escape(lane)}" style="{STYLES["lane"]}" vertex="1" '
            f'parent="1"><mxGeometry x="0" y="{i * LANE_HEIGHT}" width="{width}" '
            f'height="{LANE_HEIGHT}" as="geometry"/></mxCell>'
        )
    for node in process.nodes:
        x, y, w, h = _geometry(node)
        cells.append(
            f'<mxCell id="{node.id}" value="{escape(node.label)}" style="{STYLES[node.kind]}" '
            f'vertex="1" parent="1"><mxGeometry x="{x:.0f}" y="{y:.0f}" width="{w}" height="{h}" '
            f'as="geometry"/></mxCell>'
        )
    for i, edge in enumerate(process.edges):
        cells.append(
            f'<mxCell id="e{i}" value="{escape(edge.label)}" style="{STYLES["edge"]}" edge="1" '
            f'parent="1" source="{edge.src}" target="{edge.dst}"><mxGeometry relative="1" '
            f'as="geometry"/></mxCell>'
        )
    body = "\n        ".join(cells)
    return (
        '<mxfile host="prepwise-generator">\n'
        f'  <diagram id="{process.name}" name="{escape(process.title)}">\n'
        '    <mxGraphModel grid="1" gridSize="10" page="1" pageWidth="1800" pageHeight="700">\n'
        f"      <root>\n        {body}\n      </root>\n"
        "    </mxGraphModel>\n  </diagram>\n</mxfile>\n"
    )


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "img").mkdir(exist_ok=True)
    for process in (AS_IS, TO_BE):
        ids = {n.id for n in process.nodes}
        bad = [e for e in process.edges if e.src not in ids or e.dst not in ids]
        if bad:
            raise ValueError(f"{process.name}: edges point to unknown nodes: {bad}")
        path = OUT_DIR / f"{process.name}.drawio"
        path.write_text(render(process), encoding="utf-8")
        print(f"wrote {path.relative_to(OUT_DIR.parents[1])}")


if __name__ == "__main__":
    main()
