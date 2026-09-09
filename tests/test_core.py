from golden.core import Project, analyze


def ready_state(tmp_path):
    project = Project(tmp_path)
    state = project.initialize("Choose one")
    state["decision"] = {"currency": "USD"}
    state["criteria"] = {
        "price": {
            "id": "price",
            "name": "Price",
            "low": 100,
            "high": 200,
            "direction": "min",
            "role": "price",
        },
        "clean": {"id": "clean", "name": "Cleaning", "low": 0, "high": 10, "direction": "max"},
        "flex": {"id": "flex", "name": "Flexibility", "low": 0, "high": 10, "direction": "max"},
    }
    state["preferences"] = {
        "clean": {"weight": 1},
        "flex": {"weight": 3},
        "$price": {"utility_per_currency": 0.25},
    }
    state["options"] = {
        "a": {"id": "a", "name": "A", "values": {"price": 120, "clean": 9, "flex": 3}},
        "b": {"id": "b", "name": "B", "values": {"price": 180, "clean": 7, "flex": 10}},
    }
    return project, state


def test_fixed_anchors_do_not_change_when_irrelevant_option_added(tmp_path):
    _, state = ready_state(tmp_path)
    before = {r["id"]: r["attribute_utility"] for r in analyze(state)["options"]}
    state["options"]["irrelevant"] = {
        "id": "irrelevant",
        "name": "Irrelevant",
        "values": {"price": 200, "clean": 0, "flex": 0},
    }
    after = {r["id"]: r["attribute_utility"] for r in analyze(state)["options"]}
    assert before["a"] == after["a"]
    assert before["b"] == after["b"]


def test_hard_constraint_is_not_compensated(tmp_path):
    _, state = ready_state(tmp_path)
    state["constraints"] = [{"criterion": "price", "operator": "max", "value": 150}]
    result = analyze(state)
    row = next(row for row in result["options"] if row["id"] == "b")
    assert row["eligibility"] == "ineligible"
    assert result["leader"]["id"] == "a"


def test_missing_modeled_value_stays_unresolved(tmp_path):
    _, state = ready_state(tmp_path)
    del state["options"]["a"]["values"]["clean"]
    row = next(row for row in analyze(state)["options"] if row["id"] == "a")
    assert row["eligibility"] == "unresolved"
    assert row["attribute_utility"] is None


def test_weight_ranges_report_multiple_possible_leaders(tmp_path):
    _, state = ready_state(tmp_path)
    state["preferences"]["clean"].update({"min": 1, "max": 5})
    state["preferences"]["flex"].update({"min": 1, "max": 5})
    result = analyze(state)
    assert set(result["possible_leaders"]) == {"a", "b"}
    assert result["status"] == "conditional"
