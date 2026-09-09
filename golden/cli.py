from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import shutil
import sys
import tarfile
from pathlib import Path

from . import __version__
from .core import (
    GoldenError,
    Project,
    analyze,
    atomic_json,
    digest,
    now,
    read_json,
    slug,
    validate_criterion,
)
from .fielding import build_survey, load_result_answers
from .research import collect, discover, make_plan, validate_bundle
from .viz import build_explorer


def envelope(command: str, data=None, *, warnings=None, steps=None, status="ok") -> dict:
    return {
        "schema_version": "1.0",
        "status": status,
        "command": command,
        "data": data or {},
        "warnings": warnings or [],
        "errors": [],
        "next_steps": steps or [],
    }


def action(argv: list[str], reason: str, *, mutates=True, network=False) -> dict:
    return {"argv": argv, "reason": reason, "mutates": mutates, "uses_network": network}


def emit(result: dict, human: bool) -> None:
    if human:
        data = result.get("data", {})
        print(json.dumps(data, indent=2) if isinstance(data, (dict, list)) else data)
    else:
        print(json.dumps(result, indent=2))


def project(args) -> Project:
    return Project.find(args.project_dir)


def import_items(args, collection: str) -> dict:
    p, payload = project(args), read_json(args.file)
    items = payload if isinstance(payload, list) else payload.get(collection, [payload])
    state = p.load()
    imported = []
    for raw in items:
        item = validate_criterion(raw) if collection == "criteria" else dict(raw)
        item["id"] = slug(str(item.get("id") or item.get("name")))
        if collection == "options":
            item.setdefault("values", {})
        state[collection][item["id"]] = item
        imported.append(item["id"])
    p.save(state, f"{collection}.import", {"ids": imported, "source_hash": digest(payload)})
    singular = {"criteria": "criterion", "options": "option"}[collection]
    return envelope(
        f"golden {singular} import", {"imported": imported, "revision": state["revision"]}
    )


def cmd_init(args):
    p = Project(Path(args.project_dir))
    p.initialize(args.title)
    return envelope(
        "golden init",
        {"project_dir": str(p.root), "title": args.title},
        steps=[
            action(
                ["golden", "-C", str(p.root), "next"],
                "Inspect the next useful action",
                mutates=False,
            )
        ],
    )


def cmd_guide(args):
    return envelope(
        "golden guide",
        {
            "lifecycle": [
                "frame decision",
                "define criteria and constraints",
                "discover/import options",
                "collect evidence",
                "record preferences",
                "analyze",
                "explore",
                "report and choose",
            ],
            "principles": [
                "facts and preferences remain separate",
                "hard constraints precede utility",
                "network collection is explicit",
                "visual scenarios do not mutate preferences",
            ],
        },
    )


def cmd_version(args):
    return envelope("golden version", {"version": __version__})


def cmd_capabilities(args):
    return envelope(
        "golden capabilities",
        {
            "research": [
                "query_plans",
                "bing_rss_discovery",
                "url_collection",
                "evidence_bundles",
            ],
            "analysis": ["hard_constraints", "fixed_anchor_utility", "weight_range_sensitivity"],
            "interviews": [
                "manual",
                "native_edsl_survey",
                "humanize_registration",
                "native_results_ingest",
            ],
            "visualization": ["utility_price_explorer"],
            "transactions": False,
        },
    )


def humanize_next(state: dict, root: Path) -> dict | None:
    rounds = state.get("interview_rounds", {})
    if not rounds:
        return None
    current = list(rounds.values())[-1]
    if current["status"] == "built":
        return {
            "stage": "humanize_ready",
            "reason": "An interview survey is built but not registered as published",
            "round_id": current["id"],
            "action": action(
                [
                    "ep",
                    "humanize",
                    "create",
                    "--survey",
                    current["survey"]["path"],
                    "--name",
                    current["survey_name"],
                ],
                "Publish the reviewed EDSL survey for human response",
                network=True,
            ),
            "after": [
                "golden",
                "-C",
                str(root),
                "interview",
                "register",
                current["id"],
                "--human-survey",
                "<uuid>",
            ],
        }
    if current["status"] == "published":
        return {
            "stage": "awaiting_human_responses",
            "reason": "The published human survey has no ingested response package",
            "round_id": current["id"],
            "action": action(
                [
                    "ep",
                    "humanize",
                    "responses",
                    current["human_survey_uuid"],
                    "--output",
                    current["expected_results_path"],
                ],
                "Download native EDSL Results",
                network=True,
            ),
            "after": [
                "golden",
                "-C",
                str(root),
                "interview",
                "ingest",
                current["id"],
                "--results",
                current["expected_results_path"],
            ],
        }
    return None


def next_result(state: dict, root: Path) -> dict:
    base = ["golden", "-C", str(root)]
    if not state["decision"]:
        return {
            "stage": "framing",
            "reason": "Decision context is empty",
            "action": action(
                base + ["decision", "import", "decision.json"], "Record context and limits"
            ),
        }
    if pending_humanize := humanize_next(state, root):
        return pending_humanize
    if not state["criteria"]:
        return {
            "stage": "criteria",
            "reason": "No evaluation criteria exist",
            "action": action(
                base + ["criterion", "import", "criteria.json"], "Define fixed value scales"
            ),
        }
    if not state["options"]:
        return {
            "stage": "discovery",
            "reason": "No alternatives exist",
            "action": action(
                base + ["research", "plan", "--out", "research-plan.json"],
                "Plan candidate discovery",
            ),
        }
    if not any(key != "$price" for key in state["preferences"]):
        return {
            "stage": "preferences",
            "reason": "No consumer preference weights have been recorded",
            "action": action(
                base + ["preference", "set", "preferences.json"],
                "Record reviewed point weights or plausible ranges",
            ),
        }
    unanswered = [
        q
        for q in state["questions"].values()
        if not any(
            a["question_id"] == q["id"] and not a.get("superseded_by") for a in state["answers"]
        )
    ]
    if unanswered:
        q = unanswered[0]
        return {
            "stage": "interview",
            "reason": "A saved question is unanswered",
            "question": q,
            "action": action(
                base + ["interview", "answer", q["id"], "--file", "answer.json"],
                "Record the consumer response",
            ),
        }
    try:
        result = analyze(state)
    except GoldenError as exc:
        return {
            "stage": "model",
            "reason": exc.message,
            "action": action(
                base + ["preference", "set", "preferences.json"], "Record preference weights"
            ),
        }
    unresolved = [r for r in result["options"] if r["eligibility"] == "unresolved"]
    if unresolved:
        return {
            "stage": "evidence",
            "reason": "Missing evidence affects eligibility or comparison",
            "options": [r["id"] for r in unresolved],
            "action": action(
                base + ["research", "plan", "--out", "research-plan.json"], "Plan focused research"
            ),
        }
    analysis_stale = (
        not state["analyses"]
        or list(state["analyses"].values())[-1]["input_hash"] != result["input_hash"]
    )
    if analysis_stale:
        return {
            "stage": "analysis",
            "reason": "No current saved analysis",
            "action": action(base + ["analyze"], "Save the current comparison"),
        }
    if state["choice"]:
        return {
            "stage": "complete",
            "reason": "A choice has been recorded",
            "choice": state["choice"],
            "action": None,
        }
    return {
        "stage": "decision",
        "reason": "Current analysis is ready for exploration",
        "leader": result["leader"],
        "action": action(
            base + ["viz", "explore", "--output-dir", "reports/explorer"],
            "Build the decision explorer",
        ),
    }


def cmd_next(args):
    p = project(args)
    return envelope("golden next", next_result(p.load(), p.root))


def cmd_status(args):
    p = project(args)
    s = p.load()
    return envelope(
        "golden status",
        {
            "project": s["project"],
            "revision": s["revision"],
            "counts": {
                k: len(s[k])
                for k in [
                    "criteria",
                    "options",
                    "constraints",
                    "questions",
                    "answers",
                    "sources",
                    "claims",
                    "analyses",
                ]
            },
            "choice": s["choice"],
            "next": next_result(s, p.root),
        },
    )


def cmd_decision_import(args):
    p = project(args)
    s = p.load()
    payload = read_json(args.file)
    s["decision"] = payload
    p.save(s, "decision.import", {"source_hash": digest(payload)})
    return envelope("golden decision import", payload)


def cmd_constraint_import(args):
    p = project(args)
    s = p.load()
    payload = read_json(args.file)
    items = payload if isinstance(payload, list) else payload.get("constraints", [payload])
    for item in items:
        if (
            item.get("operator") not in {"min", "max"}
            or "criterion" not in item
            or "value" not in item
        ):
            raise GoldenError(
                "invalid_constraint", "Constraints need criterion, operator min/max, and value."
            )
    s["constraints"].extend(items)
    p.save(s, "constraints.import", {"count": len(items), "source_hash": digest(payload)})
    return envelope("golden constraint import", {"imported": len(items)})


def cmd_preference_set(args):
    p = project(args)
    s = p.load()
    payload = read_json(args.file)
    prefs = payload.get("preferences", payload)
    for key, value in prefs.items():
        if key == "$price":
            s["preferences"][key] = value
        else:
            s["preferences"][key] = value if isinstance(value, dict) else {"weight": value}
    p.save(s, "preferences.set", {"source_hash": digest(payload)})
    return envelope("golden preference set", {"preferences": s["preferences"]})


def cmd_interview_next(args):
    p = project(args)
    s = p.load()
    existing = {q["purpose"] for q in s["questions"].values()}
    templates = [
        ("situation", "What prompted this decision, and what would a good outcome look like?"),
        ("budget", "What is your comfortable budget, and what is the hard maximum?"),
        ("use_case", "How will you use the product most often?"),
        ("dissatisfaction", "What frustrates you about your current solution?"),
    ]
    purpose, text = next(
        ((a, b) for a, b in templates if a not in existing),
        ("tradeoff", "Which tradeoff between the leading options matters most to you?"),
    )
    proposal = {
        "id": f"q_{len(s['questions']) + 1:03d}",
        "purpose": purpose,
        "wording": text,
        "response_schema": {"type": "text"},
        "proposed_at": now(),
        "decision_revision": s["revision"],
    }
    return envelope("golden interview next", {"proposal": proposal, "committed": False})


def cmd_interview_build(args):
    p = project(args)
    s = p.load()
    q = read_json(args.proposal)
    q.setdefault("id", f"q_{len(s['questions']) + 1:03d}")
    q["id"] = slug(q["id"])
    q["created_at"] = now()
    s["questions"][q["id"]] = q
    p.save(s, "interview.question.build", {"id": q["id"]})
    atomic_json(p.hidden / "interviews" / f"{q['id']}.json", q)
    return envelope("golden interview build", q)


def cmd_interview_answer(args):
    p = project(args)
    s = p.load()
    if args.question_id not in s["questions"]:
        raise GoldenError("question_not_found", f"Unknown question: {args.question_id}")
    payload = read_json(args.file)
    answer = {
        "id": f"a_{len(s['answers']) + 1:03d}",
        "question_id": args.question_id,
        "respondent": "consumer",
        "answered_at": now(),
        "raw": payload.get("raw", payload),
        "structured": payload.get("structured"),
    }
    s["answers"].append(answer)
    p.save(s, "interview.answer", {"id": answer["id"], "question_id": args.question_id})
    return envelope("golden interview answer", answer)


def cmd_interview_export(args):
    p = project(args)
    state = p.load()
    rounds = state.setdefault("interview_rounds", {})
    round_id = slug(args.round_id)
    if round_id in rounds:
        raise GoldenError("interview_round_exists", f"Interview round already exists: {round_id}")
    requested = args.questions.split(",") if args.questions else list(state["questions"])
    unknown = sorted(set(requested) - set(state["questions"]))
    if unknown:
        raise GoldenError(
            "question_not_found", "Unknown interview questions.", context={"ids": unknown}
        )
    questions = [state["questions"][question_id] for question_id in requested]
    if not questions:
        raise GoldenError("no_questions", "No saved questions are available for interview export.")
    output_dir = Path(args.output_dir).resolve()
    survey = build_survey(
        questions, output_dir / "survey.ep", args.name or state["project"]["title"]
    )
    manifest = {
        "schema_version": 1,
        "id": round_id,
        "created_at": now(),
        "project_revision": state["revision"],
        "preference_hash": digest(state["preferences"]),
        "question_ids": requested,
        "survey": survey,
        "survey_name": args.name or state["project"]["title"],
        "human_survey_uuid": None,
        "results": [],
        "status": "built",
    }
    atomic_json(output_dir / "manifest.json", manifest)
    rounds[round_id] = manifest
    p.save(state, "interview.export", {"round_id": round_id, "question_ids": requested})
    preview = ["ep", "humanize", "preview", "--survey", survey["path"]]
    create = [
        "ep",
        "humanize",
        "create",
        "--survey",
        survey["path"],
        "--name",
        args.name or state["project"]["title"],
    ]
    return envelope(
        "golden interview export",
        {"round": manifest, "manifest_path": str(output_dir / "manifest.json")},
        steps=[
            action(preview, "Preview the human survey", mutates=False, network=True),
            action(create, "Create the reviewed human survey", mutates=True, network=True),
        ],
    )


def cmd_interview_register(args):
    p = project(args)
    state = p.load()
    rounds = state.setdefault("interview_rounds", {})
    if args.round_id not in rounds:
        raise GoldenError("interview_round_not_found", f"Unknown round: {args.round_id}")
    round_data = rounds[args.round_id]
    existing = round_data.get("human_survey_uuid")
    if existing and existing != args.human_survey:
        raise GoldenError(
            "human_survey_conflict",
            "The round is already registered to another human survey.",
            context={"existing": existing},
        )
    if existing == args.human_survey:
        return envelope("golden interview register", {**round_data, "idempotent": True})
    result_path = str((Path(round_data["survey"]["path"]).parent / "responses.ep").resolve())
    round_data["human_survey_uuid"] = args.human_survey
    round_data["expected_results_path"] = result_path
    round_data["status"] = "published"
    p.save(
        state,
        "interview.humanize.register",
        {"round_id": args.round_id, "human_survey_uuid": args.human_survey},
    )
    return envelope(
        "golden interview register",
        round_data,
        steps=[
            action(
                ["ep", "humanize", "responses", args.human_survey, "--output", result_path],
                "Download native EDSL Results",
                mutates=True,
                network=True,
            )
        ],
    )


def cmd_interview_ingest(args):
    p = project(args)
    state = p.load()
    rounds = state.setdefault("interview_rounds", {})
    if args.round_id not in rounds:
        raise GoldenError("interview_round_not_found", f"Unknown round: {args.round_id}")
    round_data = rounds[args.round_id]
    result_path = Path(args.results).resolve()
    answers, coverage = load_result_answers(result_path, round_data["question_ids"])
    if any(item.get("results_hash") == coverage["results_hash"] for item in round_data["results"]):
        return envelope("golden interview ingest", {"idempotent": True, "coverage": coverage})
    if not coverage["complete"] and not args.allow_partial:
        raise GoldenError(
            "incomplete_interview_results",
            "Interview Results are incomplete or invalid; no answers were imported.",
            "Review coverage or use --allow-partial deliberately.",
            coverage,
        )
    recorded_at = now()
    imported = []
    for result in answers:
        answer = {
            "id": f"a_{len(state['answers']) + 1:03d}",
            "question_id": result["question_id"],
            "respondent": result["respondent"],
            "answered_at": recorded_at,
            "raw": result["value"],
            "structured": result["value"],
            "provenance": "humanize",
            "interview_round": args.round_id,
            "project_revision_at_build": round_data["project_revision"],
            "preference_hash_at_build": round_data["preference_hash"],
            "results_hash": coverage["results_hash"],
        }
        state["answers"].append(answer)
        imported.append(answer["id"])
    result_record = {
        "path": str(result_path),
        "ingested_at": recorded_at,
        "results_hash": coverage["results_hash"],
        "coverage": coverage,
    }
    round_data["results"].append(result_record)
    round_data["status"] = "complete" if coverage["complete"] else "partial"
    p.save(
        state,
        "interview.results.ingest",
        {
            "round_id": args.round_id,
            "answer_ids": imported,
            "results_hash": coverage["results_hash"],
        },
    )
    warnings = [] if coverage["complete"] else [{"code": "partial_results", "coverage": coverage}]
    return envelope(
        "golden interview ingest",
        {"round_id": args.round_id, "imported_answers": len(imported), "coverage": coverage},
        warnings=warnings,
        steps=[
            action(
                ["golden", "-C", str(p.root), "next"],
                "Use the new human answers to choose the next action",
                mutates=False,
            )
        ],
    )


def cmd_research_plan(args):
    p = project(args)
    s = p.load()
    plan = make_plan(s)
    s["research_plans"][plan["id"]] = plan
    p.save(s, "research.plan", {"id": plan["id"]})
    atomic_json(Path(args.out), plan)
    return envelope("golden research plan", {"plan": plan, "path": str(Path(args.out).resolve())})


def cmd_research_collect(args):
    p = project(args)
    plan = read_json(args.plan)
    result = collect(p, plan)
    return envelope(
        "golden research collect",
        result,
        warnings=[r for r in result["results"] if r["status"] != "retrieved"],
    )


def cmd_research_discover(args):
    result = discover(read_json(args.plan), args.adapter)
    atomic_json(Path(args.out), result)
    warnings = [] if result["urls"] else [{"code": "no_results", "message": "No URLs found."}]
    return envelope(
        "golden research discover",
        {"plan": result, "path": str(Path(args.out).resolve())},
        warnings=warnings,
    )


def cmd_research_ingest(args):
    p = project(args)
    s = p.load()
    bundle = read_json(args.bundle)
    validate_bundle(bundle)
    key = digest(bundle)
    prior = [x for x in s.get("imports", []) if x.get("hash") == key]
    if prior:
        return envelope(
            "golden research ingest",
            {"bundle_id": bundle["bundle_id"], "idempotent": True, "import": prior[0]},
        )
    for source in bundle.get("sources", []):
        s["sources"][source["id"]] = source
    known_sources = set(s["sources"])
    for claim in bundle.get("claims", []):
        if claim["option"] not in s["options"]:
            raise GoldenError(
                "unknown_option", f"Claim references unknown option {claim['option']}."
            )
        if claim["criterion"] not in s["criteria"]:
            raise GoldenError(
                "unknown_criterion", f"Claim references unknown criterion {claim['criterion']}."
            )
        unknown_sources = sorted(set(claim["source_ids"]) - known_sources)
        if unknown_sources:
            raise GoldenError(
                "unknown_source",
                f"Claim {claim['id']} references unknown sources.",
                context={"source_ids": unknown_sources},
            )
        s["claims"].append(claim)
    affected = {(claim["option"], claim["criterion"]) for claim in bundle.get("claims", [])}
    for option_id, criterion_id in affected:
        relevant = [
            claim
            for claim in s["claims"]
            if claim["option"] == option_id and claim["criterion"] == criterion_id
        ]
        distinct_values = {json.dumps(claim["value"], sort_keys=True) for claim in relevant}
        option = s["options"][option_id]
        option.setdefault("evidence_states", {})[criterion_id] = (
            "answered" if len(distinct_values) == 1 else "contested"
        )
        option.setdefault("values", {})[criterion_id] = (
            relevant[-1]["value"] if len(distinct_values) == 1 else None
        )
    record = {"bundle_id": bundle["bundle_id"], "hash": key, "at": now()}
    s.setdefault("imports", []).append(record)
    p.save(s, "research.ingest", record)
    atomic_json(p.hidden / "imports" / f"{slug(bundle['bundle_id'])}.json", bundle)
    return envelope(
        "golden research ingest",
        {
            "sources": len(bundle.get("sources", [])),
            "claims": len(bundle.get("claims", [])),
            "import": record,
        },
    )


def cmd_sources(args):
    s = project(args).load()
    return envelope(
        "golden research sources", {"sources": list(s["sources"].values()), "claims": s["claims"]}
    )


def cmd_analyze(args):
    p = project(args)
    s = p.load()
    result = analyze(s)
    analysis_id = f"analysis_{len(s['analyses']) + 1:03d}"
    result.update({"id": analysis_id, "created_at": now()})
    s["analyses"][analysis_id] = result
    p.save(s, "analysis.run", {"id": analysis_id, "input_hash": result["input_hash"]})
    atomic_json(p.hidden / "analyses" / f"{analysis_id}.json", result)
    return envelope("golden analyze", result, warnings=result["warnings"])


def current_analysis(s):
    result = analyze(s)
    if not s["analyses"] or list(s["analyses"].values())[-1]["input_hash"] != result["input_hash"]:
        raise GoldenError(
            "analysis_stale", "Run golden analyze before building downstream artifacts."
        )
    return list(s["analyses"].values())[-1]


def cmd_explain(args):
    s = project(args).load()
    a = current_analysis(s)
    row = next((x for x in a["options"] if x["id"] == args.option_id), None)
    if not row:
        raise GoldenError("option_not_found", f"Unknown option: {args.option_id}")
    comparison = {
        "rank": next(
            (i + 1 for i, x in enumerate(a["ranking"]) if x["id"] == args.option_id), None
        ),
        "is_leader": bool(a["leader"] and a["leader"]["id"] == args.option_id),
    }
    return envelope(
        "golden explain",
        {
            "option": row,
            "comparison": comparison,
            "evidence": [c for c in s["claims"] if c["option"] == args.option_id],
        },
    )


def cmd_viz_list(args):
    return envelope(
        "golden viz list",
        {
            "views": [
                {
                    "id": "utility-price",
                    "requires": [
                        "current analysis",
                        "price criterion",
                        "numeric non-price criteria",
                    ],
                }
            ]
        },
    )


def cmd_viz_explore(args):
    p = project(args)
    s = p.load()
    a = current_analysis(s)
    manifest = build_explorer(s, a, Path(args.output_dir))
    return envelope("golden viz explore", manifest)


def cmd_scenario_import(args):
    p = project(args)
    state = p.load()
    payload = read_json(args.file)
    for criterion_id, value in payload.get("weights", {}).items():
        if criterion_id not in state["criteria"]:
            raise GoldenError("unknown_criterion", f"Unknown criterion: {criterion_id}")
        state["preferences"][criterion_id] = {"weight": float(value)}
    if "price_utility_rate" in payload:
        state["preferences"]["$price"] = {
            "utility_per_currency": float(payload["price_utility_rate"])
        }
    p.save(
        state, "scenario.import", {"source_hash": digest(payload), "reason": payload.get("reason")}
    )
    return envelope(
        "golden scenario import", {"preferences": state["preferences"], "analysis_stale": True}
    )


def cmd_report(args):
    p = project(args)
    s = p.load()
    a = current_analysis(s)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    leader = a["leader"]
    lines = [f"# {s['project']['title']}", "", f"Generated {now()}.", ""]
    if leader:
        lines += [
            f"## {a['status'].title()} recommendation: {leader['name']}",
            "",
            f"Attribute utility: {leader['attribute_utility']:.1f}; price: {leader['price']}; net utility: {leader['net_utility']:.1f}.",
            "",
        ]
    lines += [
        "## Comparison",
        "",
        "| Option | Eligibility | Price | Attribute utility | Net utility |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for row in a["options"]:
        attribute = "" if row["attribute_utility"] is None else f"{row['attribute_utility']:.1f}"
        net = "" if row["net_utility"] is None else f"{row['net_utility']:.1f}"
        lines.append(
            f"| {row['name']} | {row['eligibility']} | {row['price'] or ''} | {attribute} | {net} |"
        )
    lines += [
        "",
        "## Limits",
        "",
        "This recommendation is conditional on the recorded candidates, evidence, constraints, and additive preference model.",
        "",
        f"Possible leaders across {a['sensitivity_scenarios']} declared weight scenarios: {', '.join(a['possible_leaders']) or 'none'}.",
        "",
        "## Sources",
        "",
    ]
    for source in s["sources"].values():
        lines.append(
            f"- [{source.get('type', 'source')}]({source['url']}) (retrieved {source.get('retrieved_at', 'date unknown')})"
        )
    path = out / "report.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return envelope("golden report build", {"path": str(path.resolve()), "analysis_id": a["id"]})


def cmd_choose(args):
    p = project(args)
    s = p.load()
    if args.option_id not in s["options"]:
        raise GoldenError("option_not_found", f"Unknown option: {args.option_id}")
    s["choice"] = {"option_id": args.option_id, "reason": args.reason, "chosen_at": now()}
    p.save(s, "decision.choose", s["choice"])
    return envelope("golden decision choose", s["choice"])


def cmd_history(args):
    p = project(args)
    events = [read_json(x) for x in sorted((p.hidden / "events").glob("*.json"))]
    return envelope("golden history", {"events": events})


def cmd_export(args):
    p = project(args)
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(output, "w:gz") as archive:
        archive.add(p.hidden, arcname=".golden")
    return envelope("golden export", {"path": str(output), "size_bytes": output.stat().st_size})


def cmd_doctor(args):
    return envelope(
        "golden doctor",
        {
            "version": __version__,
            "python": platform.python_version(),
            "executable": sys.executable,
            "network_collector": True,
            "epiq_available": bool(shutil.which("epiq")),
            "edsl_available": importlib.util.find_spec("edsl") is not None,
            "ep_cli_available": bool(shutil.which("ep")),
        },
    )


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="golden")
    p.add_argument("-C", "--project-dir", default=".")
    p.add_argument("--human", action="store_true")
    sub = p.add_subparsers(dest="top", required=True)
    for name, fn in [
        ("guide", cmd_guide),
        ("version", cmd_version),
        ("capabilities", cmd_capabilities),
        ("next", cmd_next),
        ("status", cmd_status),
        ("history", cmd_history),
        ("doctor", cmd_doctor),
    ]:
        sub.add_parser(name).set_defaults(func=fn)
    q = sub.add_parser("init")
    q.add_argument("--title", required=True)
    q.set_defaults(func=cmd_init)
    q = sub.add_parser("analyze")
    q.set_defaults(func=cmd_analyze)
    for top, children in {
        "decision": [("import", cmd_decision_import), ("choose", cmd_choose)],
        "option": [("import", lambda a: import_items(a, "options"))],
        "criterion": [("import", lambda a: import_items(a, "criteria"))],
        "constraint": [("import", cmd_constraint_import)],
        "preference": [("set", cmd_preference_set)],
        "interview": [
            ("next", cmd_interview_next),
            ("build", cmd_interview_build),
            ("answer", cmd_interview_answer),
            ("export", cmd_interview_export),
            ("register", cmd_interview_register),
            ("ingest", cmd_interview_ingest),
        ],
        "research": [
            ("plan", cmd_research_plan),
            ("discover", cmd_research_discover),
            ("collect", cmd_research_collect),
            ("ingest", cmd_research_ingest),
            ("sources", cmd_sources),
        ],
        "viz": [("list", cmd_viz_list), ("explore", cmd_viz_explore)],
        "report": [("build", cmd_report)],
    }.items():
        group = sub.add_parser(top).add_subparsers(dest="child", required=True)
        for name, fn in children:
            x = group.add_parser(name)
            x.set_defaults(func=fn)
            if top in {"decision", "option", "criterion", "constraint"} and name == "import":
                x.add_argument("file")
            if top == "decision" and name == "choose":
                x.add_argument("option_id")
                x.add_argument("--reason", required=True)
            if top == "preference":
                x.add_argument("file")
            if top == "interview" and name == "build":
                x.add_argument("--proposal", required=True)
            if top == "interview" and name == "answer":
                x.add_argument("question_id")
                x.add_argument("--file", required=True)
            if top == "interview" and name == "export":
                x.add_argument("--round-id", required=True)
                x.add_argument("--output-dir", required=True)
                x.add_argument("--questions")
                x.add_argument("--name")
            if top == "interview" and name == "register":
                x.add_argument("round_id")
                x.add_argument("--human-survey", required=True)
            if top == "interview" and name == "ingest":
                x.add_argument("round_id")
                x.add_argument("--results", required=True)
                x.add_argument("--allow-partial", action="store_true")
            if top == "research" and name == "plan":
                x.add_argument("--out", required=True)
            if top == "research" and name == "collect":
                x.add_argument("--plan", required=True)
            if top == "research" and name == "discover":
                x.add_argument("--plan", required=True)
                x.add_argument("--out", required=True)
                x.add_argument("--adapter", default="bing-rss")
            if top == "research" and name == "ingest":
                x.add_argument("--bundle", required=True)
            if top == "viz" and name == "explore":
                x.add_argument("--output-dir", required=True)
            if top == "report":
                x.add_argument("--output-dir", required=True)
    q = sub.add_parser("explain")
    q.add_argument("option_id")
    q.set_defaults(func=cmd_explain)
    scenario = sub.add_parser("scenario").add_subparsers(dest="child", required=True)
    q = scenario.add_parser("import")
    q.add_argument("file")
    q.set_defaults(func=cmd_scenario_import)
    q = sub.add_parser("export")
    q.add_argument("--output", required=True)
    q.set_defaults(func=cmd_export)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        emit(args.func(args), args.human)
    except GoldenError as exc:
        result = envelope(
            "golden " + " ".join(x for x in [args.top, getattr(args, "child", None)] if x),
            status="error",
        )
        result["errors"] = [
            {"code": exc.code, "message": exc.message, "hint": exc.hint, "context": exc.context}
        ]
        print(json.dumps(result, indent=2), file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
