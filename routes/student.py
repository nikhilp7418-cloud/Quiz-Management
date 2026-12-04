from datetime import datetime, timedelta, timezone
from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, url_for
from database.db import get_db
from routes.teacher import _build_result_breakdown
from utils.decorators import role_required

student_bp = Blueprint("student", __name__, url_prefix="/student")


def _parse_utc(ts_str: str) -> datetime:
    return datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)


def _remaining_seconds(started_at: str, duration_minutes: int) -> int:
    started_dt = _parse_utc(started_at)
    deadline = started_dt + timedelta(minutes=duration_minutes)
    now = datetime.now(timezone.utc)
    return max(0, int((deadline - now).total_seconds()))


def _finalize_attempt(db, attempt_row, quiz_row, submitted_answers: dict[int, int] | None = None) -> int:
    """Evaluate an in-progress attempt, store student_results, and return result_id."""
    attempt_id = attempt_row["id"]
    quiz_id = quiz_row["id"]
    student_id = attempt_row["student_id"]

    # Check if already finalized (race-safe)
    existing_result = db.execute(
        "SELECT id FROM student_results WHERE attempt_id = ?", (attempt_id,)
    ).fetchone()
    if existing_result is not None:
        return existing_result["id"]

    questions = db.execute(
        "SELECT * FROM questions WHERE quiz_id = ? ORDER BY question_order ASC, id ASC",
        (quiz_id,),
    ).fetchall()

    # Load previously autosaved answers
    saved_rows = db.execute(
        "SELECT question_id, selected_option_id FROM attempt_answers WHERE attempt_id = ?",
        (attempt_id,),
    ).fetchall()
    merged_answers: dict[int, int | None] = {
        r["question_id"]: r["selected_option_id"] for r in saved_rows
    }

    if submitted_answers:
        for q_id, opt_id in submitted_answers.items():
            merged_answers[q_id] = opt_id

    total_questions = len(questions)
    correct_answers = 0
    total_marks = 0
    obtained_marks = 0

    for q in questions:
        q_id = q["id"]
        q_marks = q["marks"]
        total_marks += q_marks

        selected_opt_id = merged_answers.get(q_id)
        valid_opt = None
        if selected_opt_id is not None:
            valid_opt = db.execute(
                "SELECT id, is_correct FROM answer_options WHERE id = ? AND question_id = ?",
                (selected_opt_id, q_id),
            ).fetchone()

        if valid_opt is None:
            selected_opt_id = None
            is_corr = 0
        else:
            is_corr = 1 if valid_opt["is_correct"] == 1 else 0

        if is_corr:
            correct_answers += 1
            obtained_marks += q_marks

        db.execute(
            """
            INSERT INTO attempt_answers (attempt_id, question_id, selected_option_id, is_correct)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(attempt_id, question_id)
            DO UPDATE SET selected_option_id = excluded.selected_option_id,
                          is_correct = excluded.is_correct
            """,
            (attempt_id, q_id, selected_opt_id, is_corr),
        )

    incorrect_answers = total_questions - correct_answers
    percentage = round((obtained_marks / total_marks) * 100, 1) if total_marks > 0 else 0.0
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    db.execute(
        """
        UPDATE quiz_attempts
        SET status = 'submitted', submitted_at = ?
        WHERE id = ?
        """,
        (now_str, attempt_id),
    )

    res_cur = db.execute(
        """
        INSERT INTO student_results
            (attempt_id, student_id, quiz_id, total_questions, correct_answers, incorrect_answers,
             total_marks, obtained_marks, percentage, completed_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            attempt_id,
            student_id,
            quiz_id,
            total_questions,
            correct_answers,
            incorrect_answers,
            total_marks,
            obtained_marks,
            percentage,
            now_str,
        ),
    )
    db.commit()
    return res_cur.lastrowid


@student_bp.route("/dashboard")
@role_required("student")
def dashboard():
    db = get_db()
    student_id = g.user["id"]

    quizzes = db.execute(
        """
        SELECT
            q.*,
            u.full_name AS teacher_name,
            (SELECT COUNT(*) FROM questions WHERE quiz_id = q.id) AS question_count,
            qa.id AS attempt_id,
            qa.status AS attempt_status,
            qa.started_at AS attempt_started_at,
            sr.id AS result_id,
            sr.percentage AS result_percentage,
            sr.obtained_marks AS obtained_marks,
            sr.total_marks AS total_marks,
            sr.completed_at AS completed_at
        FROM quizzes q
        JOIN users u ON u.id = q.teacher_id
        LEFT JOIN quiz_attempts qa ON qa.quiz_id = q.id AND qa.student_id = ?
        LEFT JOIN student_results sr ON sr.attempt_id = qa.id
        WHERE (SELECT COUNT(*) FROM questions WHERE quiz_id = q.id) > 0
        ORDER BY q.created_at DESC, q.id DESC
        """,
        (student_id,),
    ).fetchall()

    available_quizzes = []
    completed_quizzes = []
    for row in quizzes:
        if row["attempt_status"] == "submitted" and row["result_id"] is not None:
            completed_quizzes.append(row)
        else:
            available_quizzes.append(row)

    results_history = db.execute(
        """
        SELECT sr.*, q.title AS quiz_title
        FROM student_results sr
        JOIN quizzes q ON q.id = sr.quiz_id
        WHERE sr.student_id = ?
        ORDER BY sr.completed_at ASC, sr.id ASC
        """,
        (student_id,),
    ).fetchall()

    percentages = [r["percentage"] for r in results_history]
    avg_score = round(sum(percentages) / len(percentages), 1) if percentages else 0.0
    best_score = max(percentages) if percentages else 0.0
    total_correct = sum(r["correct_answers"] for r in results_history)
    total_incorrect = sum(r["incorrect_answers"] for r in results_history)

    chart_data = {
        "labels": [
            r["quiz_title"][:20] + ("..." if len(r["quiz_title"]) > 20 else "")
            for r in results_history
        ],
        "scores": [r["percentage"] for r in results_history],
        "accuracy": [total_correct, total_incorrect],
    }

    return render_template(
        "student/dashboard.html",
        available_quizzes=available_quizzes,
        completed_quizzes=completed_quizzes,
        available_count=len(available_quizzes),
        completed_count=len(completed_quizzes),
        avg_score=avg_score,
        best_score=best_score,
        chart_data=chart_data,
    )


@student_bp.route("/quizzes/<int:quiz_id>/start", methods=["POST"])
@role_required("student")
def start_quiz(quiz_id: int):
    db = get_db()
    student_id = g.user["id"]

    quiz = db.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
    if quiz is None:
        abort(404)

    question_count = db.execute(
        "SELECT COUNT(*) FROM questions WHERE quiz_id = ?", (quiz_id,)
    ).fetchone()[0]
    if question_count == 0:
        flash("This quiz has no questions yet and cannot be started.", "warning")
        return redirect(url_for("student.dashboard"))

    existing_attempt = db.execute(
        "SELECT * FROM quiz_attempts WHERE quiz_id = ? AND student_id = ?",
        (quiz_id, student_id),
    ).fetchone()

    if existing_attempt is not None:
        if existing_attempt["status"] == "submitted":
            res = db.execute(
                "SELECT id FROM student_results WHERE attempt_id = ?",
                (existing_attempt["id"],),
            ).fetchone()
            flash("You have already submitted this quiz. Multiple attempts are not allowed.", "info")
            if res:
                return redirect(url_for("student.view_result", result_id=res["id"]))
            return redirect(url_for("student.dashboard"))
        # Already in_progress -> resume
        return redirect(url_for("student.take_quiz", quiz_id=quiz_id))

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    db.execute(
        """
        INSERT INTO quiz_attempts (quiz_id, student_id, started_at, status)
        VALUES (?, ?, ?, 'in_progress')
        """,
        (quiz_id, student_id, now_str),
    )
    db.commit()

    return redirect(url_for("student.take_quiz", quiz_id=quiz_id))


@student_bp.route("/quizzes/<int:quiz_id>/take", methods=["GET"])
@role_required("student")
def take_quiz(quiz_id: int):
    db = get_db()
    student_id = g.user["id"]

    quiz = db.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
    if quiz is None:
        abort(404)

    attempt = db.execute(
        "SELECT * FROM quiz_attempts WHERE quiz_id = ? AND student_id = ?",
        (quiz_id, student_id),
    ).fetchone()

    if attempt is None:
        flash('Click "Start Quiz" to begin your timed attempt.', "info")
        return redirect(url_for("student.dashboard"))

    if attempt["status"] == "submitted":
        res = db.execute(
            "SELECT id FROM student_results WHERE attempt_id = ?", (attempt["id"],)
        ).fetchone()
        flash("You have already completed this quiz.", "info")
        if res:
            return redirect(url_for("student.view_result", result_id=res["id"]))
        return redirect(url_for("student.dashboard"))

    remaining_secs = _remaining_seconds(attempt["started_at"], quiz["duration_minutes"])
    if remaining_secs <= 0:
        result_id = _finalize_attempt(db, attempt, quiz)
        flash("Your quiz time expired. Your saved answers were automatically submitted.", "warning")
        return redirect(url_for("student.view_result", result_id=result_id))

    # SECURITY: Never select or pass `is_correct` while taking the quiz!
    q_rows = db.execute(
        "SELECT id, quiz_id, question_text, question_order, marks FROM questions WHERE quiz_id = ? ORDER BY question_order ASC, id ASC",
        (quiz_id,),
    ).fetchall()

    saved_rows = db.execute(
        "SELECT question_id, selected_option_id FROM attempt_answers WHERE attempt_id = ?",
        (attempt["id"],),
    ).fetchall()
    saved_map = {r["question_id"]: r["selected_option_id"] for r in saved_rows}

    questions = []
    for q in q_rows:
        opt_rows = db.execute(
            "SELECT id, option_text, option_order FROM answer_options WHERE question_id = ? ORDER BY option_order ASC, id ASC",
            (q["id"],),
        ).fetchall()
        questions.append(
            {
                "id": q["id"],
                "question_text": q["question_text"],
                "question_order": q["question_order"],
                "marks": q["marks"],
                "selected_option_id": saved_map.get(q["id"]),
                "options": [
                    {"id": o["id"], "option_text": o["option_text"], "option_order": o["option_order"]}
                    for o in opt_rows
                ],
            }
        )

    return render_template(
        "student/take_quiz.html",
        quiz=quiz,
        attempt=attempt,
        questions=questions,
        remaining_seconds=remaining_secs,
    )


@student_bp.route("/quizzes/<int:quiz_id>/save-answer", methods=["POST"])
@role_required("student")
def save_answer(quiz_id: int):
    db = get_db()
    student_id = g.user["id"]

    quiz = db.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
    if quiz is None:
        return jsonify({"ok": False, "error": "Quiz not found."}), 404

    attempt = db.execute(
        "SELECT * FROM quiz_attempts WHERE quiz_id = ? AND student_id = ?",
        (quiz_id, student_id),
    ).fetchone()
    if attempt is None or attempt["status"] != "in_progress":
        return jsonify({"ok": False, "error": "No active quiz attempt."}), 400

    # Allow tiny 5-second clock skew grace
    deadline = _parse_utc(attempt["started_at"]) + timedelta(minutes=quiz["duration_minutes"])
    raw_remaining = int((deadline - datetime.now(timezone.utc)).total_seconds())
    if raw_remaining < -5:
        return jsonify({"ok": False, "error": "Time expired."}), 400
    remaining = max(0, raw_remaining)

    payload = request.get_json(silent=True) or {}
    question_id = payload.get("question_id")
    option_id = payload.get("option_id")

    try:
        question_id = int(question_id)
        option_id = int(option_id)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid question or option."}), 400

    q_check = db.execute(
        "SELECT id FROM questions WHERE id = ? AND quiz_id = ?",
        (question_id, quiz_id),
    ).fetchone()
    opt_check = db.execute(
        "SELECT id FROM answer_options WHERE id = ? AND question_id = ?",
        (option_id, question_id),
    ).fetchone()

    if q_check is None or opt_check is None:
        return jsonify({"ok": False, "error": "Option does not match question."}), 400

    db.execute(
        """
        INSERT INTO attempt_answers (attempt_id, question_id, selected_option_id, is_correct)
        VALUES (?, ?, ?, 0)
        ON CONFLICT(attempt_id, question_id)
        DO UPDATE SET selected_option_id = excluded.selected_option_id
        """,
        (attempt["id"], question_id, option_id),
    )
    db.commit()
    return jsonify({"ok": True, "remaining_seconds": remaining})


@student_bp.route("/quizzes/<int:quiz_id>/submit", methods=["POST"])
@role_required("student")
def submit_quiz(quiz_id: int):
    db = get_db()
    student_id = g.user["id"]

    quiz = db.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
    if quiz is None:
        abort(404)

    attempt = db.execute(
        "SELECT * FROM quiz_attempts WHERE quiz_id = ? AND student_id = ?",
        (quiz_id, student_id),
    ).fetchone()

    if attempt is None:
        flash("No active attempt found for this quiz.", "danger")
        return redirect(url_for("student.dashboard"))

    if attempt["status"] == "submitted":
        res = db.execute(
            "SELECT id FROM student_results WHERE attempt_id = ?", (attempt["id"],)
        ).fetchone()
        flash("Duplicate submission prevented. This quiz was already submitted.", "warning")
        if res:
            return redirect(url_for("student.view_result", result_id=res["id"]))
        return redirect(url_for("student.dashboard"))

    submitted_answers: dict[int, int] = {}
    for key, val in request.form.items():
        if key.startswith("question_") and val.isdigit():
            q_id_part = key[len("question_") :]
            if q_id_part.isdigit():
                submitted_answers[int(q_id_part)] = int(val)

    result_id = _finalize_attempt(db, attempt, quiz, submitted_answers)
    flash("Quiz submitted and evaluated! Here are your results.", "success")
    return redirect(url_for("student.view_result", result_id=result_id))


@student_bp.route("/results")
@role_required("student")
def results_history():
    db = get_db()
    student_id = g.user["id"]

    results = db.execute(
        """
        SELECT sr.*, q.title AS quiz_title, q.duration_minutes
        FROM student_results sr
        JOIN quizzes q ON q.id = sr.quiz_id
        WHERE sr.student_id = ?
        ORDER BY sr.completed_at DESC, sr.id DESC
        """,
        (student_id,),
    ).fetchall()

    ordered_for_chart = list(reversed(results))
    chart_data = {
        "labels": [
            r["quiz_title"][:22] + ("..." if len(r["quiz_title"]) > 22 else "")
            for r in ordered_for_chart
        ],
        "scores": [r["percentage"] for r in ordered_for_chart],
    }

    return render_template(
        "student/results_history.html",
        results=results,
        chart_data=chart_data,
    )


@student_bp.route("/results/<int:result_id>")
@role_required("student")
def view_result(result_id: int):
    db = get_db()
    result = db.execute(
        """
        SELECT
            sr.*,
            u.full_name AS student_name,
            u.email AS student_email,
            q.title AS quiz_title,
            q.description AS quiz_description
        FROM student_results sr
        JOIN users u ON u.id = sr.student_id
        JOIN quizzes q ON q.id = sr.quiz_id
        WHERE sr.id = ?
        """,
        (result_id,),
    ).fetchone()

    if result is None:
        abort(404)
    if result["student_id"] != g.user["id"]:
        abort(403)

    breakdown = _build_result_breakdown(db, result["attempt_id"], result["quiz_id"])
    return render_template(
        "student/result.html",
        result=result,
        breakdown=breakdown,
        is_teacher_view=False,
    )
