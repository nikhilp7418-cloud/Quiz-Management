import json
import re
from datetime import datetime, timedelta, timezone
import pytest
from app import create_app
from config import TestConfig
from database.db import get_db, init_db
from database.seed import seed_database


@pytest.fixture()
def app(tmp_path):
    db_file = tmp_path / "test_quiz.db"

    class LocalTestConfig(TestConfig):
        DATABASE_PATH = str(db_file)
        WTF_CSRF_ENABLED = True

    application = create_app(LocalTestConfig)
    with application.app_context():
        init_db()
        seed_database()
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()


def _extract_csrf(html_bytes: bytes) -> str:
    html = html_bytes.decode("utf-8")
    m = re.search(r'name="csrf_token"\s+value="([a-f0-9]+)"', html)
    assert m, "CSRF token not found in page"
    return m.group(1)


def _login(client, email: str, password: str):
    resp = client.get("/login")
    csrf = _extract_csrf(resp.data)
    return client.post(
        "/login",
        data={"email": email, "password": password, "csrf_token": csrf},
        follow_redirects=True,
    )


def test_registration_and_login_flow(client, app):
    # Invalid registration (short password + mismatch)
    resp = client.get("/register")
    csrf = _extract_csrf(resp.data)
    bad = client.post(
        "/register",
        data={
            "full_name": "Test User",
            "email": "newstudent@example.com",
            "password": "123",
            "confirm_password": "456",
            "role": "student",
            "csrf_token": csrf,
        },
    )
    assert bad.status_code == 400
    assert b"at least 6 characters" in bad.data

    # Valid registration
    ok = client.post(
        "/register",
        data={
            "full_name": "Jordan Taylor",
            "email": "jordan@example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "role": "student",
            "csrf_token": csrf,
        },
        follow_redirects=True,
    )
    assert ok.status_code == 200
    assert b"Student Dashboard" in ok.data

    # Verify password was hashed in DB
    with app.app_context():
        row = get_db().execute(
            "SELECT password_hash, role FROM users WHERE email = ?",
            ("jordan@example.com",),
        ).fetchone()
        assert row is not None
        assert row["password_hash"] != "Password@123"
        assert row["role"] == "student"

    # Logout
    csrf_dash = _extract_csrf(ok.data)
    out = client.post("/logout", data={"csrf_token": csrf_dash}, follow_redirects=True)
    assert out.status_code == 200
    assert b"Welcome Back" in out.data


def test_rbac_enforcement_and_csrf(client):
    # Unauthenticated access redirects to login
    unauth = client.get("/teacher/dashboard", follow_redirects=False)
    assert unauth.status_code == 302
    assert "/login" in unauth.headers["Location"]

    # Student cannot access teacher features
    _login(client, "alex@student.edu", "Student@123")
    forbidden_teacher = client.get("/teacher/dashboard")
    assert forbidden_teacher.status_code == 403

    forbidden_create = client.get("/teacher/quizzes/new")
    assert forbidden_create.status_code == 403

    # Missing CSRF token on POST is rejected
    no_csrf = client.post("/logout", data={})
    assert no_csrf.status_code == 403


def test_teacher_quiz_crud_and_results_view(client, app):
    dash = _login(client, "teacher@quizflow.edu", "Teacher@123")
    assert b"Teacher Dashboard" in dash.data

    # Student dashboard blocked for teacher
    assert client.get("/student/dashboard").status_code == 403

    # Create quiz
    new_page = client.get("/teacher/quizzes/new")
    csrf = _extract_csrf(new_page.data)
    questions_payload = [
        {
            "id": None,
            "question_text": "What is 2 + 2?",
            "marks": 2,
            "correct_index": 1,
            "options": [
                {"id": None, "option_text": "3"},
                {"id": None, "option_text": "4"},
                {"id": None, "option_text": "5"},
                {"id": None, "option_text": "6"},
            ],
        }
    ]
    created = client.post(
        "/teacher/quizzes/new",
        data={
            "csrf_token": csrf,
            "title": "Quick Math Check",
            "description": "Basic arithmetic verification quiz.",
            "duration_minutes": "5",
            "questions_json": json.dumps(questions_payload),
        },
        follow_redirects=True,
    )
    assert created.status_code == 200
    assert b"Quick Math Check" in created.data

    with app.app_context():
        quiz = get_db().execute(
            "SELECT * FROM quizzes WHERE title = ?", ("Quick Math Check",)
        ).fetchone()
        assert quiz is not None
        quiz_id = quiz["id"]

    # Edit quiz
    edit_page = client.get(f"/teacher/quizzes/{quiz_id}/edit")
    csrf_edit = _extract_csrf(edit_page.data)
    edited_payload = [
        {
            "id": None,
            "question_text": "What is 3 * 3?",
            "marks": 1,
            "correct_index": 2,
            "options": [
                {"id": None, "option_text": "6"},
                {"id": None, "option_text": "8"},
                {"id": None, "option_text": "9"},
                {"id": None, "option_text": "12"},
            ],
        }
    ]
    edited = client.post(
        f"/teacher/quizzes/{quiz_id}/edit",
        data={
            "csrf_token": csrf_edit,
            "title": "Updated Math Check",
            "description": "Updated arithmetic quiz description.",
            "duration_minutes": "7",
            "questions_json": json.dumps(edited_payload),
        },
        follow_redirects=True,
    )
    assert edited.status_code == 200
    assert b"Updated Math Check" in edited.data

    # Delete quiz
    csrf_del = _extract_csrf(edited.data)
    deleted = client.post(
        f"/teacher/quizzes/{quiz_id}/delete",
        data={"csrf_token": csrf_del},
        follow_redirects=True,
    )
    assert deleted.status_code == 200
    assert b"has been deleted" in deleted.data


def test_student_take_evaluate_and_single_attempt_enforcement(client, app):
    dash = _login(client, "alex@student.edu", "Student@123")
    assert b"Python Fundamentals" in dash.data

    with app.app_context():
        db = get_db()
        quiz = db.execute(
            "SELECT id FROM quizzes WHERE title LIKE 'Python Fundamentals%'"
        ).fetchone()
        quiz_id = quiz["id"]
        questions = db.execute(
            "SELECT id FROM questions WHERE quiz_id = ? ORDER BY question_order ASC",
            (quiz_id,),
        ).fetchall()

        # Fetch correct and wrong option ids
        form_answers = {}
        first_q_id = questions[0]["id"]
        first_correct_opt = db.execute(
            "SELECT id FROM answer_options WHERE question_id = ? AND is_correct = 1",
            (first_q_id,),
        ).fetchone()["id"]

        for idx, q in enumerate(questions):
            # Answer first 4 correctly, last 1 incorrectly -> 4/5 = 80.0%
            want_correct = 1 if idx < 4 else 0
            opt = db.execute(
                "SELECT id FROM answer_options WHERE question_id = ? AND is_correct = ? LIMIT 1",
                (q["id"], want_correct),
            ).fetchone()
            form_answers[f"question_{q['id']}"] = str(opt["id"])

    # Start quiz
    csrf_dash = _extract_csrf(dash.data)
    take_resp = client.post(
        f"/student/quizzes/{quiz_id}/start",
        data={"csrf_token": csrf_dash},
        follow_redirects=True,
    )
    assert take_resp.status_code == 200
    assert b"Time Remaining:" in take_resp.data
    # Correct answers must NOT be exposed before submission
    assert b"is_correct" not in take_resp.data
    assert b"Correct Answer" not in take_resp.data

    # Autosave one answer via JSON endpoint
    csrf_take = _extract_csrf(take_resp.data)
    save_resp = client.post(
        f"/student/quizzes/{quiz_id}/save-answer",
        data=json.dumps({"question_id": first_q_id, "option_id": first_correct_opt}),
        content_type="application/json",
        headers={"X-CSRF-Token": csrf_take},
    )
    assert save_resp.status_code == 200
    assert save_resp.get_json()["ok"] is True

    # Submit quiz
    submit_data = {"csrf_token": csrf_take, **form_answers}
    result_resp = client.post(
        f"/student/quizzes/{quiz_id}/submit",
        data=submit_data,
        follow_redirects=True,
    )
    assert result_resp.status_code == 200
    assert b"Results Dashboard" in result_resp.data
    assert b"Alex Rivera" in result_resp.data
    assert b"80.0%" in result_resp.data
    assert b"4 / 5" in result_resp.data

    # Prevent multiple submissions / attempts on the same quiz
    retry_start = client.post(
        f"/student/quizzes/{quiz_id}/start",
        data={"csrf_token": csrf_take},
        follow_redirects=True,
    )
    assert retry_start.status_code == 200
    assert b"already submitted this quiz" in retry_start.data

    retry_submit = client.post(
        f"/student/quizzes/{quiz_id}/submit",
        data=submit_data,
        follow_redirects=True,
    )
    assert retry_submit.status_code == 200
    assert b"Duplicate submission prevented" in retry_submit.data


def test_timer_expiration_auto_submits_saved_answers(client, app):
    dash = _login(client, "maya@student.edu", "Student@123")
    csrf = _extract_csrf(dash.data)

    with app.app_context():
        db = get_db()
        sql_quiz = db.execute(
            "SELECT id FROM quizzes WHERE title LIKE 'Relational Databases%'"
        ).fetchone()
        quiz_id = sql_quiz["id"]
        maya_id = db.execute(
            "SELECT id FROM users WHERE email = ?", ("maya@student.edu",)
        ).fetchone()["id"]

    # Start quiz
    take_resp = client.post(
        f"/student/quizzes/{quiz_id}/start",
        data={"csrf_token": csrf},
        follow_redirects=True,
    )
    assert take_resp.status_code == 200

    # Backdate started_at in DB to simulate timer expiry
    with app.app_context():
        db = get_db()
        expired_ts = (datetime.now(timezone.utc) - timedelta(minutes=30)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        db.execute(
            "UPDATE quiz_attempts SET started_at = ? WHERE quiz_id = ? AND student_id = ?",
            (expired_ts, quiz_id, maya_id),
        )
        db.commit()

    # Loading take_quiz after expiration auto-finalizes and redirects to result
    expired_resp = client.get(f"/student/quizzes/{quiz_id}/take", follow_redirects=True)
    assert expired_resp.status_code == 200
    assert b"time expired" in expired_resp.data
    assert b"Results Dashboard" in expired_resp.data


def test_all_dashboard_and_results_pages_render(client):
    # Teacher pages
    _login(client, "teacher@quizflow.edu", "Teacher@123")
    for path in ["/teacher/dashboard", "/teacher/quizzes/new", "/teacher/quizzes/1/edit", "/teacher/quizzes/1/results", "/teacher/results", "/teacher/results/1"]:
        resp = client.get(path)
        assert resp.status_code == 200, f"Failed on {path}"

    # Logout & check Student pages
    dash = client.get("/teacher/dashboard")
    csrf = _extract_csrf(dash.data)
    client.post("/logout", data={"csrf_token": csrf})

    _login(client, "alex@student.edu", "Student@123")
    for path in ["/student/dashboard", "/student/results"]:
        resp = client.get(path)
        assert resp.status_code == 200, f"Failed on {path}"

