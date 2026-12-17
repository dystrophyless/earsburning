"""Public planning artifacts. Never serialize a graph journal or role transcript."""
import json
from pathlib import Path

from . import tasks
from .delivery import write


def split(summary):
    parts = summary.replace("\r\n", "\n").split("\n## Implementation plan\n")
    if len(parts) != 2:
        raise ValueError("Expected one implementation plan")
    spec, body = parts
    ui, _, plan = body.partition("\n")
    if ui not in ("UI: required", "UI: none") or not plan.strip():
        raise ValueError("Missing UI declaration or plan")
    tasks.shared_sections(spec)
    return spec.strip(), ui, plan.strip()


def folder(number):
    return f"docs/specs/features/issue-{number}"


def design_ready(tree, issue, ui, cards):
    paths = [Path(name) for card in cards for name in card["files"]]
    required = (ui == "UI: required" or
                any(label.lower() in {"design", "ui", "frontend"} for label in issue["labels"]) or
                any(p.suffix.lower() in {".tsx", ".jsx", ".css", ".html", ".vue", ".svelte"}
                    or p.parts[0].lower() in {"frontend", "landing", "design-system"} for p in paths))
    if not required:
        return True
    name = folder(issue["number"]) + "/ui-spec.md"
    tasks.safe_path(name, tree)
    path = tree / name
    if ui != "UI: required" or not path.is_file():
        return False
    lines = path.read_text(encoding="utf8").splitlines()
    return [line for line in lines if line.startswith("Status:")] == ["Status: Approved"]


def artifacts(state):
    root = folder(state["issue"])
    cards = [t for t in state["tasks"] if not t["id"].startswith("fix-")]
    return {f"{root}/{name}": (text.strip() + "\n").encode("utf8") for name, text in (
        ("spec.md", state["outputs"]["pm"]),
        ("plan.md", state["ui"] + "\n" + state["technical_plan"]),
        ("tasks.json", json.dumps(cards, ensure_ascii=False, indent=2)),
    )}


def materialize(tree, state):
    files = artifacts(state)
    for name, data in files.items():
        tasks.safe_path(name, tree)
        path = tree / name
        if path.exists() and path.read_bytes() != data:
            raise ValueError("Existing feature documents differ from reviewed plan")
    write(tree, files)
