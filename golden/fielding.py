from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from typing import Any

from .core import GoldenError, digest


def _edsl():
    try:
        from edsl import (
            QuestionFreeText,
            QuestionMultipleChoice,
            QuestionNumerical,
            Results,
            Survey,
        )
    except ImportError as exc:
        raise GoldenError(
            "edsl_not_installed",
            "EDSL is required for interview export and ingestion.",
            "Install Golden with its edsl extra.",
        ) from exc
    return QuestionFreeText, QuestionMultipleChoice, QuestionNumerical, Results, Survey


def build_survey(questions: list[dict], path: Path, title: str) -> dict:
    QuestionFreeText, QuestionMultipleChoice, QuestionNumerical, _, Survey = _edsl()
    edsl_questions = []
    for question in questions:
        schema = question.get("response_schema", {"type": "text"})
        common = {"question_name": question["id"], "question_text": question["wording"]}
        if schema.get("type") in {"multiple_choice", "choice"}:
            options = schema.get("options")
            if not isinstance(options, list) or len(options) < 2:
                raise GoldenError(
                    "invalid_question_schema",
                    f"Question {question['id']} needs at least two response options.",
                )
            edsl_questions.append(QuestionMultipleChoice(**common, question_options=options))
        elif schema.get("type") in {"number", "numeric"}:
            kwargs = dict(common)
            if schema.get("min") is not None:
                kwargs["min_value"] = schema["min"]
            if schema.get("max") is not None:
                kwargs["max_value"] = schema["max"]
            edsl_questions.append(QuestionNumerical(**kwargs))
        else:
            edsl_questions.append(QuestionFreeText(**common))
    survey = Survey(questions=edsl_questions, name=title)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with redirect_stdout(StringIO()):
            saved = survey.git.save(str(path), message=f"Build Golden interview: {title}")
            Survey.git.load(saved.get("path", str(path)))
    except Exception as exc:
        raise GoldenError(
            "edsl_save_failed",
            "Could not save and verify the native EDSL Survey.",
            context={"error": str(exc), "path": str(path)},
        ) from exc
    return {
        "path": str(Path(saved.get("path", path)).resolve()),
        "commit": saved.get("commit"),
        "question_count": len(edsl_questions),
    }


def _field(row: dict[str, Any], dotted: str) -> Any:
    if dotted in row:
        return row[dotted]
    current: Any = row
    for part in dotted.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def load_result_answers(path: Path, question_ids: list[str]) -> tuple[list[dict], dict]:
    _, _, _, Results, _ = _edsl()
    try:
        with redirect_stdout(StringIO()):
            rows = Results.git.load(str(path)).to_dicts()
    except Exception as exc:
        raise GoldenError(
            "invalid_edsl_results",
            "Could not load the native EDSL Results package.",
            context={"path": str(path), "error": str(exc)},
        ) from exc
    answers, problems = [], []
    seen = set()
    for row_index, row in enumerate(rows):
        respondent = (
            _field(row, "agent.agent_name")
            or _field(row, "agent.name")
            or _field(row, "agent_name")
            or _field(row, "respondent_id")
            or f"respondent_{row_index + 1:03d}"
        )
        for question_id in question_ids:
            value = _field(row, f"answer.{question_id}")
            if value is None:
                value = _field(row, question_id)
            if value is None:
                problems.append(
                    {
                        "row": row_index,
                        "respondent": respondent,
                        "question_id": question_id,
                        "problem": "missing_answer",
                    }
                )
                continue
            key = (respondent, question_id)
            if key in seen:
                problems.append(
                    {
                        "row": row_index,
                        "respondent": respondent,
                        "question_id": question_id,
                        "problem": "duplicate_answer",
                    }
                )
                continue
            seen.add(key)
            answers.append(
                {"respondent": str(respondent), "question_id": question_id, "value": value}
            )
    coverage = {
        "rows": len(rows),
        "answers": len(answers),
        "respondents": sorted({answer["respondent"] for answer in answers}),
        "questions": question_ids,
        "problems": problems,
        "complete": bool(answers) and not problems,
        "results_hash": digest(path.read_bytes().hex()),
    }
    return answers, coverage
