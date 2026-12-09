"""Guards for the verified promotion of the mutable latest release."""

from __future__ import annotations

from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
PROMOTE = WORKFLOWS / "promote-seerapi-data-latest.yml"
BUILD = WORKFLOWS / "build-seerapi-data-db.yml"


def _workflow(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _steps(workflow: dict) -> str:
    job = next(iter(workflow["jobs"].values()))
    return "\n".join(str(step.get("run", "")) for step in job["steps"])


def test_promotion_is_not_part_of_the_build_workflow() -> None:
    assert "seerapi-data-latest" not in BUILD.read_text(encoding="utf-8")


def test_promotion_runs_only_after_a_successful_main_build() -> None:
    workflow = _workflow(PROMOTE)
    trigger = workflow[True] if True in workflow else workflow["on"]
    run = trigger["workflow_run"]
    assert run["workflows"] == ["Build SeerAPI Data DB"]
    assert run["branches"] == ["main"]
    assert run["types"] == ["completed"]
    condition = next(iter(workflow["jobs"].values()))["if"]
    assert "github.event.workflow_run.conclusion == 'success'" in condition
    assert "head_repository.full_name == github.repository" in condition


def test_promotion_verifies_every_advertised_asset() -> None:
    body = _steps(_workflow(PROMOTE))
    assert "sha256sum --check seerapi-data.sqlite.sha256" in body
    assert 'asset_digest "$name"' in body
    assert "seerapi-data.sqlite.sha256" in body
    assert "seerapi-v5-verified.sha256" in body
    assert "seerapi-data-verified.sha256" in body
    assert "seer-portrait-assets/1" in body
    assert "seer-supplement-index" in body
    assert "cmp " in body


def test_promotion_advertises_only_after_readback() -> None:
    workflow = _workflow(PROMOTE)
    steps = [step["name"] for step in next(iter(workflow["jobs"].values()))["steps"]]
    assert steps.index("Verify every byte before advertising it") < steps.index(
        "Point the mutable latest release at the verified snapshot"
    )
    body = _steps(workflow)
    assert "--clobber" in body
    assert body.count("gh release download") >= 2