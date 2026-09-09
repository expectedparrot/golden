import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).parents[1]


def run(project, *args, ok=True):
    proc = subprocess.run(
        [sys.executable, "-m", "golden", "-C", str(project), *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert (proc.returncode == 0) is ok, proc.stderr
    return json.loads(proc.stdout if ok else proc.stderr)


def write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return str(path)


def test_end_to_end_and_idempotent_evidence(tmp_path):
    decision = write(tmp_path / "decision.json", {"currency": "USD", "hard_budget": 200})
    criteria = write(
        tmp_path / "criteria.json",
        [
            {
                "id": "price",
                "name": "Price",
                "low": 100,
                "high": 200,
                "direction": "min",
                "role": "price",
            },
            {"id": "flex", "name": "Flexibility", "low": 0, "high": 100, "direction": "max"},
            {"id": "clean", "name": "Cleaning", "low": 0, "high": 100, "direction": "max"},
        ],
    )
    options = write(
        tmp_path / "options.json",
        [
            {"id": "simple", "name": "Simple", "values": {}},
            {"id": "duo", "name": "Duo", "values": {}},
        ],
    )
    prefs = write(
        tmp_path / "prefs.json", {"flex": 2, "clean": 1, "$price": {"utility_per_currency": 0.3}}
    )
    bundle = {
        "schema_version": 1,
        "bundle_id": "demo",
        "sources": [
            {"id": "s1", "url": "https://example.invalid/review", "type": "professional_review"}
        ],
        "claims": [],
    }
    for oid, values in {
        "simple": {"price": 120, "flex": 20, "clean": 95},
        "duo": {"price": 180, "flex": 100, "clean": 75},
    }.items():
        for criterion, value in values.items():
            bundle["claims"].append(
                {
                    "id": f"{oid}_{criterion}",
                    "option": oid,
                    "criterion": criterion,
                    "value": value,
                    "source_ids": ["s1"],
                    "excerpt": "Fictional fixture",
                }
            )
    bundle_path = write(tmp_path / "bundle.json", bundle)
    run(tmp_path, "init", "--title", "Air fryer")
    run(tmp_path, "decision", "import", decision)
    run(tmp_path, "criterion", "import", criteria)
    run(tmp_path, "option", "import", options)
    run(tmp_path, "preference", "set", prefs)
    first = run(tmp_path, "research", "ingest", "--bundle", bundle_path)
    second = run(tmp_path, "research", "ingest", "--bundle", bundle_path)
    assert first["data"]["claims"] == 6
    assert second["data"]["idempotent"] is True
    result = run(tmp_path, "analyze")
    assert result["data"]["leader"]["id"] == "duo"
    out = tmp_path / "explorer"
    run(tmp_path, "viz", "explore", "--output-dir", str(out))
    assert (out / "index.html").exists()
    data = json.loads((out / "data.json").read_text())
    duo = next(product for product in data["products"] if product["id"] == "duo")
    assert duo["scores"]["flex"] == 100
    run(tmp_path, "report", "build", "--output-dir", str(tmp_path / "report"))
    assert "Duo" in (tmp_path / "report" / "report.md").read_text()


def test_next_is_read_only(tmp_path):
    run(tmp_path, "init", "--title", "Test")
    state = tmp_path / ".golden" / "state.json"
    before = state.read_bytes()
    run(tmp_path, "next")
    assert state.read_bytes() == before


def test_conflicting_claim_makes_value_unresolved(tmp_path):
    criteria = write(
        tmp_path / "criteria.json",
        [{"id": "quality", "name": "Quality", "low": 0, "high": 10, "direction": "max"}],
    )
    options = write(tmp_path / "options.json", [{"id": "a", "name": "A", "values": {}}])
    run(tmp_path, "init", "--title", "Conflict")
    run(tmp_path, "criterion", "import", criteria)
    run(tmp_path, "option", "import", options)
    for number, value in [(1, 7), (2, 9)]:
        bundle = {
            "schema_version": 1,
            "bundle_id": f"b{number}",
            "sources": [{"id": f"s{number}", "url": f"https://example.invalid/{number}"}],
            "claims": [
                {
                    "id": f"c{number}",
                    "option": "a",
                    "criterion": "quality",
                    "value": value,
                    "source_ids": [f"s{number}"],
                    "excerpt": "fixture",
                }
            ],
        }
        run(tmp_path, "research", "ingest", "--bundle", write(tmp_path / f"b{number}.json", bundle))
    state = json.loads((tmp_path / ".golden" / "state.json").read_text())
    assert state["options"]["a"]["evidence_states"]["quality"] == "contested"
    assert state["options"]["a"]["values"]["quality"] is None


def test_edsl_humanize_export_and_results_ingest(tmp_path):
    from edsl import Agent, Model, Results, Scenario, Survey
    from edsl.results.result import Result

    run(tmp_path, "init", "--title", "Human interview")
    run(
        tmp_path,
        "decision",
        "import",
        write(tmp_path / "decision.json", {"category": "appliance", "currency": "USD"}),
    )
    run(
        tmp_path,
        "criterion",
        "import",
        write(
            tmp_path / "criteria.json",
            [{"id": "quality", "name": "Quality", "low": 0, "high": 10, "direction": "max"}],
        ),
    )
    proposal = write(
        tmp_path / "question.json",
        {
            "id": "tradeoff_1",
            "purpose": "tradeoff",
            "wording": "Would you pay $20 more for easier cleaning?",
            "response_schema": {"type": "multiple_choice", "options": ["Yes", "No", "Unsure"]},
        },
    )
    run(tmp_path, "interview", "build", "--proposal", proposal)
    output = tmp_path / "round"
    exported = run(
        tmp_path,
        "interview",
        "export",
        "--round-id",
        "round_1",
        "--output-dir",
        str(output),
    )
    assert exported["next_steps"][0]["argv"][:3] == ["ep", "humanize", "preview"]
    assert run(tmp_path, "next")["data"]["stage"] == "humanize_ready"
    survey = Survey.git.load(output / "survey.ep")
    assert survey.question_names == ["tradeoff_1"]
    run(tmp_path, "interview", "register", "round_1", "--human-survey", "survey-uuid")
    assert run(tmp_path, "next")["data"]["stage"] == "awaiting_human_responses"

    result = Result(
        agent=Agent(name="human-1"),
        scenario=Scenario(),
        model=Model("test"),
        iteration=0,
        answer={"tradeoff_1": "Yes"},
        survey=survey,
    )
    results_path = tmp_path / "responses.ep"
    Results(survey=survey, data=[result]).git.save(results_path)
    ingested = run(
        tmp_path,
        "interview",
        "ingest",
        "round_1",
        "--results",
        str(results_path),
    )
    assert ingested["data"]["imported_answers"] == 1
    state = json.loads((tmp_path / ".golden" / "state.json").read_text())
    answer = state["answers"][0]
    assert answer["raw"] == "Yes"
    assert answer["provenance"] == "humanize"
    assert answer["preference_hash_at_build"]
