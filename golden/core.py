from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import UTC, datetime
from itertools import product
from pathlib import Path
from typing import Any


class GoldenError(Exception):
    def __init__(self, code: str, message: str, hint: str = "", context: dict | None = None):
        super().__init__(message)
        self.code, self.message, self.hint, self.context = code, message, hint, context or {}


def now() -> str:
    return datetime.now(UTC).isoformat()


def slug(value: str) -> str:
    result = "".join(c.lower() if c.isalnum() else "_" for c in value).strip("_")
    while "__" in result:
        result = result.replace("__", "_")
    if not result:
        raise GoldenError("invalid_id", "The value does not produce a usable identifier.")
    return result


def digest(data: Any) -> str:
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def read_json(path: str | Path) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise GoldenError("file_not_found", f"File does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise GoldenError("invalid_json", f"Invalid JSON in {path}: {exc}") from exc


def atomic_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class Project:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.hidden = self.root / ".golden"
        self.state_path = self.hidden / "state.json"

    @classmethod
    def find(cls, start: str | Path = ".") -> "Project":
        current = Path(start).resolve()
        for path in (current, *current.parents):
            project = cls(path)
            if project.state_path.exists():
                return project
        raise GoldenError("project_not_found", "No .golden project found.", "Run golden init.")

    def initialize(self, title: str) -> dict:
        if self.state_path.exists():
            raise GoldenError("project_exists", f"A Golden project already exists at {self.root}.")
        state = {
            "schema_version": 1,
            "project": {"title": title, "created_at": now(), "currency": "USD"},
            "decision": {},
            "criteria": {},
            "options": {},
            "constraints": [],
            "preferences": {},
            "questions": {},
            "answers": [],
            "interview_rounds": {},
            "sources": {},
            "claims": [],
            "research_plans": {},
            "analyses": {},
            "choice": None,
            "revision": 0,
        }
        self.hidden.mkdir(parents=True)
        for directory in ["events", "research/documents", "analyses", "interviews", "imports"]:
            (self.hidden / directory).mkdir(parents=True, exist_ok=True)
        self.save(state, "project.init", {"title": title})
        return state

    def load(self) -> dict:
        if not self.state_path.exists():
            raise GoldenError("project_not_found", f"No Golden project at {self.root}.")
        return read_json(self.state_path)

    def save(self, state: dict, event_type: str, payload: dict) -> None:
        state["revision"] = int(state.get("revision", 0)) + 1
        event = {
            "id": f"evt_{state['revision']:06d}",
            "at": now(),
            "type": event_type,
            "payload": payload,
            "state_hash": digest(state),
        }
        atomic_json(self.hidden / "events" / f"{event['id']}.json", event)
        atomic_json(self.state_path, state)


def validate_criterion(item: dict) -> dict:
    required = {"id", "name", "low", "high", "direction"}
    missing = sorted(required - item.keys())
    if missing:
        raise GoldenError(
            "invalid_criterion",
            "Criterion is missing required fields.",
            context={"missing": missing},
        )
    if item["direction"] not in {"max", "min"} or float(item["high"]) <= float(item["low"]):
        raise GoldenError("invalid_criterion", f"Invalid scale for criterion {item['id']}.")
    item = dict(item)
    item["id"] = slug(str(item["id"]))
    return item


def value_score(criterion: dict, value: float) -> tuple[float, bool]:
    low, high = float(criterion["low"]), float(criterion["high"])
    outside = value < low or value > high
    scaled = (min(high, max(low, value)) - low) / (high - low)
    return (scaled if criterion["direction"] == "max" else 1 - scaled) * 100, outside


def normalized_weights(criteria: dict, preferences: dict) -> dict[str, float]:
    ids = [key for key in criteria if key != "price" and criteria[key].get("role") != "price"]
    raw = {key: max(0.0, float(preferences.get(key, {}).get("weight", 1))) for key in ids}
    total = sum(raw.values())
    if not ids or total <= 0:
        raise GoldenError(
            "invalid_preferences", "At least one non-price criterion needs positive weight."
        )
    return {key: value / total for key, value in raw.items()}


def plausible_weights(criteria: dict, preferences: dict) -> list[dict[str, float]]:
    """Enumerate range endpoints and midpoints for transparent sensitivity checks."""
    ids = [key for key in criteria if key != "price" and criteria[key].get("role") != "price"]
    ranges = []
    for key in ids:
        preference = preferences.get(key, {})
        point = float(preference.get("weight", 1))
        low = float(preference.get("min", point))
        high = float(preference.get("max", point))
        if low < 0 or high < low:
            raise GoldenError("invalid_preferences", f"Invalid weight range for {key}.")
        ranges.append(sorted({low, (low + high) / 2, high}))
    scenarios = []
    for raw in product(*ranges):
        total = sum(raw)
        if total > 0:
            scenarios.append(dict(zip(ids, (value / total for value in raw), strict=True)))
    return scenarios


def analyze(state: dict) -> dict:
    criteria, options = state["criteria"], state["options"]
    if not criteria or not options:
        raise GoldenError("analysis_not_ready", "Analysis requires criteria and options.")
    weights = normalized_weights(criteria, state["preferences"])
    price_id = next(
        (k for k, v in criteria.items() if v.get("role") == "price" or k == "price"), None
    )
    price_rate = float(state["preferences"].get("$price", {}).get("utility_per_currency", 0.45))
    rows, warnings = [], []
    for option_id, option in options.items():
        observations = option.get("values", {})
        missing = [key for key in weights if observations.get(key) is None]
        eligibility, reasons = "eligible", []
        for constraint in state["constraints"]:
            value = observations.get(constraint["criterion"])
            if value is None:
                eligibility = "unresolved"
                reasons.append(f"Missing {constraint['criterion']}")
            elif constraint["operator"] == "max" and float(value) > float(constraint["value"]):
                eligibility = "ineligible"
                reasons.append(f"{constraint['criterion']} exceeds maximum")
            elif constraint["operator"] == "min" and float(value) < float(constraint["value"]):
                eligibility = "ineligible"
                reasons.append(f"{constraint['criterion']} is below minimum")
        contributions, outside = {}, []
        if missing:
            utility = net = None
            if eligibility == "eligible":
                eligibility = "unresolved"
            reasons.append("Missing modeled values: " + ", ".join(missing))
        else:
            for key, weight in weights.items():
                score, clipped = value_score(criteria[key], float(observations[key]))
                contributions[key] = round(weight * score, 6)
                if clipped:
                    outside.append(key)
            utility = sum(contributions.values())
            price = float(observations.get(price_id, 0)) if price_id else 0
            net = utility - price_rate * price
        if outside:
            warnings.append({"option": option_id, "clipped_criteria": outside})
        rows.append(
            {
                "id": option_id,
                "name": option["name"],
                "eligibility": eligibility,
                "reasons": reasons,
                "attribute_utility": utility,
                "net_utility": net,
                "price": observations.get(price_id) if price_id else None,
                "contributions": contributions,
            }
        )
    ranked = sorted(
        (r for r in rows if r["eligibility"] == "eligible" and r["net_utility"] is not None),
        key=lambda r: (-r["net_utility"], r["id"]),
    )
    scenarios = plausible_weights(criteria, state["preferences"])
    scenario_leaders: set[str] = set()
    for scenario in scenarios:
        scores = {}
        for row in ranked:
            option = options[row["id"]]
            utility = 0.0
            for key, weight in scenario.items():
                score, _ = value_score(criteria[key], float(option["values"][key]))
                utility += weight * score
            scores[row["id"]] = utility - price_rate * float(row["price"] or 0)
        if scores:
            best = max(scores.values())
            scenario_leaders.update(
                key for key, value in scores.items() if abs(value - best) <= 1e-9
            )
    if not ranked:
        status = "no_eligible_option"
    elif len(scenario_leaders) == 1 and not any(row["eligibility"] == "unresolved" for row in rows):
        status = "robust"
    else:
        status = "conditional"
    return {
        "status": status,
        "weights": weights,
        "price_utility_rate": price_rate,
        "ranking": ranked,
        "options": rows,
        "leader": ranked[0] if ranked else None,
        "possible_leaders": sorted(scenario_leaders),
        "sensitivity_scenarios": len(scenarios),
        "warnings": warnings,
        "input_hash": digest(
            {k: state[k] for k in ["criteria", "options", "constraints", "preferences"]}
        ),
    }
