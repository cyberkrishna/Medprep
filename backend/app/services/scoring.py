"""Server-side answer evaluation.

Scoring rules (spec section 7):
- single_correct / assertion_reason / clinical_scenario / image_based:
  exactly one selected option, must match the single correct answer.
- multiple_correct: all-or-nothing — selected set must equal correct set.

Negative marking is a future enhancement (spec section 13); the hook for it
is `marks_for()` so exam-specific rules can be added in one place.
"""

from ..models.schemas import QuestionType


def is_correct(question: dict, selected: list[str]) -> bool:
    correct = set(question.get("correct_answers", []))
    chosen = set(selected)
    if not chosen:
        return False

    qtype = question.get("question_type")
    if qtype == QuestionType.multiple_correct.value:
        return chosen == correct
    # All single-answer types
    return len(chosen) == 1 and chosen == correct


def marks_for(question: dict, correct: bool, skipped: bool) -> float:
    """1 mark per correct answer for now. Extend here for negative marking
    or exam-specific blueprints (e.g. NEET: +4 / -1)."""
    if skipped:
        return 0.0
    return 1.0 if correct else 0.0
