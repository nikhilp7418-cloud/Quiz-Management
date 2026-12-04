import re

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def validate_registration(full_name: str, email: str, password: str, confirm_password: str, role: str) -> list[str]:
    """Validate user registration fields and return a list of error messages."""
    errors: list[str] = []

    full_name = (full_name or "").strip()
    email = (email or "").strip().lower()
    role = (role or "").strip().lower()

    if len(full_name) < 2 or len(full_name) > 100:
        errors.append("Full name must be between 2 and 100 characters.")

    if not EMAIL_REGEX.match(email):
        errors.append("Please enter a valid email address.")

    if len(password or "") < 6:
        errors.append("Password must be at least 6 characters long.")

    if password != confirm_password:
        errors.append("Password and confirm password do not match.")

    if role not in ("teacher", "student"):
        errors.append("Role must be either Teacher or Student.")

    return errors


def validate_quiz_payload(title: str, description: str, duration_raw: str | int, questions: list[dict]) -> tuple[list[str], dict]:
    """Validate quiz creation/edit payload and return (errors, cleaned_data)."""
    errors: list[str] = []

    clean_title = (title or "").strip()
    clean_desc = (description or "").strip()

    if len(clean_title) < 3 or len(clean_title) > 150:
        errors.append("Quiz title must be between 3 and 150 characters.")

    if len(clean_desc) < 5 or len(clean_desc) > 1000:
        errors.append("Quiz description must be between 5 and 1000 characters.")

    try:
        duration_minutes = int(duration_raw)
        if duration_minutes < 1 or duration_minutes > 180:
            errors.append("Quiz duration must be between 1 and 180 minutes.")
    except (TypeError, ValueError):
        duration_minutes = 0
        errors.append("Quiz duration must be a valid whole number of minutes.")

    if not questions or len(questions) == 0:
        errors.append("Please add at least one multiple-choice question.")

    cleaned_questions: list[dict] = []
    for idx, q in enumerate(questions, start=1):
        q_text = (q.get("question_text") or "").strip()
        options = [(opt.get("option_text") or "").strip() for opt in q.get("options", [])]
        correct_idx = q.get("correct_index")
        marks_raw = q.get("marks", 1)

        if len(q_text) < 3:
            errors.append(f"Question {idx}: question text must be at least 3 characters.")

        if len(options) != 4 or any(len(opt) == 0 for opt in options):
            errors.append(f"Question {idx}: all 4 answer options must be filled in.")

        try:
            marks = int(marks_raw)
            if marks < 1 or marks > 100:
                errors.append(f"Question {idx}: marks must be between 1 and 100.")
        except (TypeError, ValueError):
            marks = 1
            errors.append(f"Question {idx}: marks must be a valid integer.")

        try:
            correct_index = int(correct_idx)
            if correct_index not in (0, 1, 2, 3):
                raise ValueError()
        except (TypeError, ValueError):
            correct_index = -1
            errors.append(f"Question {idx}: please select the correct answer option.")

        cleaned_questions.append(
            {
                "id": q.get("id"),
                "question_text": q_text,
                "marks": marks,
                "correct_index": correct_index,
                "options": [
                    {
                        "id": q.get("options", [])[opt_i].get("id")
                        if opt_i < len(q.get("options", []))
                        else None,
                        "option_text": options[opt_i] if opt_i < len(options) else "",
                    }
                    for opt_i in range(4)
                ],
            }
        )

    cleaned = {
        "title": clean_title,
        "description": clean_desc,
        "duration_minutes": duration_minutes,
        "questions": cleaned_questions,
    }
    return errors, cleaned
