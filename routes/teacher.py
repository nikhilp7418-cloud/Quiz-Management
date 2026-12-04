import json
from datetime import datetime, timezone
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from database.db import get_db
from utils.decorators import role_required
from utils.validators import validate_quiz_payload

teacher_bp = Blueprint("teacher", __name__, url_prefix="/teacher")


def _parse_questions_from_form(form) -> list[dict]:
    """Parse questions either from JSON payload or indexed form fields."""
    raw_json = (form.get("questions_json") or "").strip()
    if raw_json:
        try:
            data = json.loads(raw_json)
            if isinstance(data, list):
                return data
        except json.JSONDecodeError:
            return []

    questions = []
    idx = 0
    while f"question_text_{idx}" in form:
        q_id_raw = form.get(f"question_id_{idx}")
        q_id = int(q_id_raw) if q_id_raw and q_id_raw.isdigit() else None
        options = []
        for opt_i in range(4):
            opt_id_raw = form.get(f"option_id_{idx}_{opt_i}")
            opt_id = int(opt_id_raw) if opt_id_raw and opt_id_raw.isdigit() else None
            options.append(
                {
                    "id": opt_id,
                    "option_text": form.get(f"option_{idx}_{opt_i}", ""),
                }
            )
        questions.append(
            {
                "id": q_id,
                "question_text": form.get(f"question_text_{idx}", ""),
                "marks": form.get(f"marks_{idx}", 1),
                "correct_index": form.get(f"correct_{idx}"),
                "options": options,
            }
        )
        idx += 1
    return questions


def _get_owned_quiz_or_404(quiz_id: int):
    db = get_db()
    quiz = db.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
    if quiz is None:
        abort(404)
    if quiz["teacher_id"] != g.user["id"]:
        abort(403)
    return quiz


def _load_quiz_with_questions(quiz_id: int) -> list[dict]:
    db = get_db()
    q_rows = db.execute(
        "SELECT * FROM questions WHERE quiz_id = ? ORDER BY question_order ASC, id ASC",
        (quiz_id,),
    ).fetchall()

    questions = []
    for q in q_rows:
        opt_rows = db.execute(
            "SELECT * FROM answer_options WHERE question_id = ? ORDER BY option_order ASC, id ASC",
            (q["id"],),
        ).fetchall()
        correct_index = 0
        opts = []
        for i, opt in enumerate(opt_rows):
            if opt["is_correct"]:
                correct_index = i
            opts.append({"id": opt["id"], "option_text": opt["option_text"]})
        questions.append(
            {
                "id": q["id"],
                "question_text": q["question_text"],
                "marks": q["marks"],
                "correct_index": correct_index,
                "options": opts,
            }
        )
    return questions


def _save_quiz_questions(db, quiz_id: int, cleaned_questions: list[dict]) -> None:
    """Create, update, or delete questions and answer options for a quiz."""
    existing_q_ids = {
        row["id"]
        for row in db.execute(
            "SELECT id FROM questions WHERE quiz_id = ?", (quiz_id,)
        ).fetchall()
    }
    kept_q_ids = set()

    for order_idx, q in enumerate(cleaned_questions, start=1):
        q_id = q.get("id")
        if q_id is not None:
            try:
                q_id = int(q_id)
            except (TypeError, ValueError):
                q_id = None

        if q_id and q_id in existing_q_ids:
            db.execute(
                """
                UPDATE questions
                SET question_text = ?, question_order = ?, marks = ?
                WHERE id = ? AND quiz_id = ?
                """,
                (q["question_text"], order_idx, q["marks"], q_id, quiz_id),
            )
            kept_q_ids.add(q_id)
        else:
            cur = db.execute(
                """
                INSERT INTO questions (quiz_id, question_text, question_order, marks)
                VALUES (?, ?, ?, ?)
                """,
                (quiz_id, q["question_text"], order_idx, q["marks"]),
            )
            q_id = cur.lastrowid
            kept_q_ids.add(q_id)

        existing_opt_rows = db.execute(
            "SELECT id FROM answer_options WHERE question_id = ? ORDER BY option_order ASC, id ASC",
            (q_id,),
        ).fetchall()
        existing_opt_ids = [r["id"] for r in existing_opt_rows]
        kept_opt_ids = set()

        for opt_order, opt in enumerate(q["options"], start=1):
            is_correct = 1 if (opt_order - 1) == q["correct_index"] else 0
            opt_id = opt.get("id")
            if opt_id is not None:
                try:
                    opt_id = int(opt_id)
                except (TypeError, ValueError):
                    opt_id = None

            if opt_id and opt_id in existing_opt_ids:
                db.execute(
                    """
                    UPDATE answer_options
                    SET option_text = ?, option_order = ?, is_correct = ?
                    WHERE id = ? AND question_id = ?
                    """,
                    (opt["option_text"], opt_order, is_correct, opt_id, q_id),
                )
                kept_opt_ids.add(opt_id)
            else:
                o_cur = db.execute(
                    """
                    INSERT INTO answer_options (question_id, option_text, option_order, is_correct)
                    VALUES (?, ?, ?, ?)
                    """,
                    (q_id, opt["option_text"], opt_order, is_correct),
                )
                kept_opt_ids.add(o_cur.lastrowid)

        for old_opt_id in existing_opt_ids:
            if old_opt_id not in kept_opt_ids:
                db.execute("DELETE FROM answer_options WHERE id = ?", (old_opt_id,))

    for old_q_id in existing_q_ids:
        if old_q_id not in kept_q_ids:
            db.execute("DELETE FROM questions WHERE id = ?", (old_q_id,))


@teacher_bp.route("/dashboard")
@role_required("teacher")
def dashboard():
    db = get_db()
    teacher_id = g.user["id"]

    quizzes = db.execute(
        """
        SELECT
            q.*,
            COUNT(DISTINCT qs.id) AS question_count,
            COALESCE(SUM(qs.marks), 0) AS total_marks_sum,
            COUNT(DISTINCT sr.id) AS attempt_count,
            ROUND(AVG(sr.percentage), 1) AS avg_percentage
        FROM quizzes q
        LEFT JOIN questions qs ON qs.quiz_id = q.id
        LEFT JOIN student_results sr ON sr.quiz_id = q.id
        WHERE q.teacher_id = ?
        GROUP BY q.id
        ORDER BY q.created_at DESC, q.id DESC
        """,
        (teacher_id,),
    ).fetchall()

    # Aggregate total questions carefully (not multiplied by results join)
    quiz_cards = []
    total_questions = 0
    for q in quizzes:
        q_count = db.execute(
            "SELECT COUNT(*) FROM questions WHERE quiz_id = ?", (q["id"],)
        ).fetchone()[0]
        total_questions += q_count
        quiz_cards.append(
            {
                "id": q["id"],
                "title": q["title"],
                "description": q["description"],
                "duration_minutes": q["duration_minutes"],
                "created_at": q["created_at"],
                "question_count": q_count,
                "attempt_count": q["attempt_count"] or 0,
                "avg_percentage": q["avg_percentage"] if q["avg_percentage"] is not None else 0.0,
            }
        )

    stats_row = db.execute(
        """
        SELECT
            COUNT(sr.id) AS total_attempts,
            COUNT(DISTINCT sr.student_id) AS unique_students,
            ROUND(AVG(sr.percentage), 1) AS overall_avg
        FROM student_results sr
        JOIN quizzes q ON q.id = sr.quiz_id
        WHERE q.teacher_id = ?
        """,
        (teacher_id,),
    ).fetchone()

    recent_results = db.execute(
        """
        SELECT
            sr.*,
            u.full_name AS student_name,
            u.email AS student_email,
            q.title AS quiz_title
        FROM student_results sr
        JOIN users u ON u.id = sr.student_id
        JOIN quizzes q ON q.id = sr.quiz_id
        WHERE q.teacher_id = ?
        ORDER BY sr.completed_at DESC, sr.id DESC
        LIMIT 8
        """,
        (teacher_id,),
    ).fetchall()

    chart_data = {
        "labels": [c["title"][:24] + ("..." if len(c["title"]) > 24 else "") for c in quiz_cards],
        "avg_scores": [c["avg_percentage"] for c in quiz_cards],
        "attempts": [c["attempt_count"] for c in quiz_cards],
    }

    return render_template(
        "teacher/dashboard.html",
        quizzes=quiz_cards,
        total_quizzes=len(quiz_cards),
        total_questions=total_questions,
        total_attempts=stats_row["total_attempts"] or 0,
        unique_students=stats_row["unique_students"] or 0,
        overall_avg=stats_row["overall_avg"] if stats_row["overall_avg"] is not None else 0.0,
        recent_results=recent_results,
        chart_data=chart_data,
    )


@teacher_bp.route("/quizzes/new", methods=["GET", "POST"])
@role_required("teacher")
def create_quiz():
    if request.method == "POST":
        title = request.form.get("title", "")
        description = request.form.get("description", "")
        duration_raw = request.form.get("duration_minutes", "")
        raw_questions = _parse_questions_from_form(request.form)

        errors, cleaned = validate_quiz_payload(title, description, duration_raw, raw_questions)
        if errors:
            for err in errors:
                flash(err, "danger")
            return (
                render_template(
                    "teacher/quiz_form.html",
                    mode="create",
                    quiz={
                        "title": title,
                        "description": description,
                        "duration_minutes": duration_raw or 10,
                    },
                    questions_data=cleaned["questions"]
                    if cleaned["questions"]
                    else _default_empty_questions(),
                ),
                400,
            )

        db = get_db()
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        cur = db.execute(
            """
            INSERT INTO quizzes (title, description, duration_minutes, teacher_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                cleaned["title"],
                cleaned["description"],
                cleaned["duration_minutes"],
                g.user["id"],
                now_str,
                now_str,
            ),
        )
        quiz_id = cur.lastrowid
        _save_quiz_questions(db, quiz_id, cleaned["questions"])
        db.commit()

        flash(f'Quiz "{cleaned["title"]}" created with {len(cleaned["questions"])} question(s)!', "success")
        return redirect(url_for("teacher.dashboard"))

    return render_template(
        "teacher/quiz_form.html",
        mode="create",
        quiz={"title": "", "description": "", "duration_minutes": 10},
        questions_data=_default_empty_questions(),
    )


def _default_empty_questions() -> list[dict]:
    return [
        {
            "id": None,
            "question_text": "",
            "marks": 1,
            "correct_index": 0,
            "options": [
                {"id": None, "option_text": ""},
                {"id": None, "option_text": ""},
                {"id": None, "option_text": ""},
                {"id": None, "option_text": ""},
            ],
        }
    ]


@teacher_bp.route("/quizzes/<int:quiz_id>/edit", methods=["GET", "POST"])
@role_required("teacher")
def edit_quiz(quiz_id: int):
    quiz = _get_owned_quiz_or_404(quiz_id)

    if request.method == "POST":
        title = request.form.get("title", "")
        description = request.form.get("description", "")
        duration_raw = request.form.get("duration_minutes", "")
        raw_questions = _parse_questions_from_form(request.form)

        errors, cleaned = validate_quiz_payload(title, description, duration_raw, raw_questions)
        if errors:
            for err in errors:
                flash(err, "danger")
            return (
                render_template(
                    "teacher/quiz_form.html",
                    mode="edit",
                    quiz={
                        "id": quiz["id"],
                        "title": title,
                        "description": description,
                        "duration_minutes": duration_raw,
                    },
                    questions_data=cleaned["questions"]
                    if cleaned["questions"]
                    else _default_empty_questions(),
                ),
                400,
            )

        db = get_db()
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            """
            UPDATE quizzes
            SET title = ?, description = ?, duration_minutes = ?, updated_at = ?
            WHERE id = ? AND teacher_id = ?
            """,
            (
                cleaned["title"],
                cleaned["description"],
                cleaned["duration_minutes"],
                now_str,
                quiz_id,
                g.user["id"],
            ),
        )
        _save_quiz_questions(db, quiz_id, cleaned["questions"])
        db.commit()

        flash(f'Quiz "{cleaned["title"]}" updated successfully.', "success")
        return redirect(url_for("teacher.dashboard"))

    questions_data = _load_quiz_with_questions(quiz_id)
    if not questions_data:
        questions_data = _default_empty_questions()

    return render_template(
        "teacher/quiz_form.html",
        mode="edit",
        quiz=quiz,
        questions_data=questions_data,
    )


@teacher_bp.route("/quizzes/<int:quiz_id>/delete", methods=["POST"])
@role_required("teacher")
def delete_quiz(quiz_id: int):
    quiz = _get_owned_quiz_or_404(quiz_id)
    db = get_db()
    db.execute("DELETE FROM quizzes WHERE id = ? AND teacher_id = ?", (quiz_id, g.user["id"]))
    db.commit()
    flash(f'Quiz "{quiz["title"]}" has been deleted.', "info")
    return redirect(url_for("teacher.dashboard"))


@teacher_bp.route("/quizzes/<int:quiz_id>/results")
@role_required("teacher")
def quiz_results(quiz_id: int):
    quiz = _get_owned_quiz_or_404(quiz_id)
    db = get_db()

    results = db.execute(
        """
        SELECT
            sr.*,
            u.full_name AS student_name,
            u.email AS student_email,
            qa.started_at
        FROM student_results sr
        JOIN users u ON u.id = sr.student_id
        JOIN quiz_attempts qa ON qa.id = sr.attempt_id
        WHERE sr.quiz_id = ?
        ORDER BY sr.percentage DESC, sr.completed_at DESC
        """,
        (quiz_id,),
    ).fetchall()

    question_count = db.execute(
        "SELECT COUNT(*) FROM questions WHERE quiz_id = ?", (quiz_id,)
    ).fetchone()[0]

    percentages = [r["percentage"] for r in results]
    avg_score = round(sum(percentages) / len(percentages), 1) if percentages else 0.0
    highest_score = max(percentages) if percentages else 0.0
    lowest_score = min(percentages) if percentages else 0.0
    pass_count = sum(1 for p in percentages if p >= 60.0)

    chart_data = {
        "student_names": [r["student_name"] for r in results],
        "scores": [r["percentage"] for r in results],
        "buckets": [
            sum(1 for p in percentages if p < 50),
            sum(1 for p in percentages if 50 <= p < 75),
            sum(1 for p in percentages if 75 <= p < 90),
            sum(1 for p in percentages if p >= 90),
        ],
    }

    return render_template(
        "teacher/quiz_results.html",
        quiz=quiz,
        question_count=question_count,
        results=results,
        avg_score=avg_score,
        highest_score=highest_score,
        lowest_score=lowest_score,
        pass_count=pass_count,
        chart_data=chart_data,
    )


@teacher_bp.route("/results")
@role_required("teacher")
def all_results():
    db = get_db()
    teacher_id = g.user["id"]
    selected_quiz_id = request.args.get("quiz_id", type=int)

    quizzes = db.execute(
        "SELECT id, title FROM quizzes WHERE teacher_id = ? ORDER BY title ASC",
        (teacher_id,),
    ).fetchall()

    query = """
        SELECT
            sr.*,
            u.full_name AS student_name,
            u.email AS student_email,
            q.title AS quiz_title
        FROM student_results sr
        JOIN users u ON u.id = sr.student_id
        JOIN quizzes q ON q.id = sr.quiz_id
        WHERE q.teacher_id = ?
    """
    params = [teacher_id]
    if selected_quiz_id:
        query += " AND q.id = ?"
        params.append(selected_quiz_id)
    query += " ORDER BY sr.completed_at DESC, sr.id DESC"

    results = db.execute(query, params).fetchall()

    return render_template(
        "teacher/all_results.html",
        results=results,
        quizzes=quizzes,
        selected_quiz_id=selected_quiz_id,
    )


@teacher_bp.route("/results/<int:result_id>")
@role_required("teacher")
def view_student_result(result_id: int):
    db = get_db()
    result = db.execute(
        """
        SELECT
            sr.*,
            u.full_name AS student_name,
            u.email AS student_email,
            q.title AS quiz_title,
            q.description AS quiz_description,
            q.teacher_id
        FROM student_results sr
        JOIN users u ON u.id = sr.student_id
        JOIN quizzes q ON q.id = sr.quiz_id
        WHERE sr.id = ?
        """,
        (result_id,),
    ).fetchone()

    if result is None:
        abort(404)
    if result["teacher_id"] != g.user["id"]:
        abort(403)

    breakdown = _build_result_breakdown(db, result["attempt_id"], result["quiz_id"])
    return render_template(
        "student/result.html",
        result=result,
        breakdown=breakdown,
        is_teacher_view=True,
    )


def _build_result_breakdown(db, attempt_id: int, quiz_id: int) -> list[dict]:
    questions = db.execute(
        "SELECT * FROM questions WHERE quiz_id = ? ORDER BY question_order ASC, id ASC",
        (quiz_id,),
    ).fetchall()
    answers_rows = db.execute(
        "SELECT * FROM attempt_answers WHERE attempt_id = ?",
        (attempt_id,),
    ).fetchall()
    selected_map = {a["question_id"]: a["selected_option_id"] for a in answers_rows}

    breakdown = []
    for q in questions:
        options = db.execute(
            "SELECT * FROM answer_options WHERE question_id = ? ORDER BY option_order ASC, id ASC",
            (q["id"],),
        ).fetchall()
        selected_id = selected_map.get(q["id"])
        correct_opt = next((o for o in options if o["is_correct"] == 1), None)
        is_correct = selected_id is not None and correct_opt is not None and selected_id == correct_opt["id"]
        breakdown.append(
            {
                "question_text": q["question_text"],
                "marks": q["marks"],
                "options": options,
                "selected_option_id": selected_id,
                "correct_option_id": correct_opt["id"] if correct_opt else None,
                "is_correct": is_correct,
            }
        )
    return breakdown
