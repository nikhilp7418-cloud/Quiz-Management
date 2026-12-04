from datetime import datetime, timedelta, timezone
from werkzeug.security import generate_password_hash
from database.db import get_db


def _iso_utc(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def seed_database() -> None:
    """Populate initial demo users, quizzes, questions, and sample results if empty."""
    db = get_db()
    existing_users = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if existing_users > 0:
        return

    now = datetime.now(timezone.utc)

    # 1. Seed Users
    users = [
        ("Dr. Sarah Jenkins", "teacher@quizflow.edu", generate_password_hash("Teacher@123"), "teacher"),
        ("Alex Rivera", "alex@student.edu", generate_password_hash("Student@123"), "student"),
        ("Maya Patel", "maya@student.edu", generate_password_hash("Student@123"), "student"),
        ("Liam Chen", "liam@student.edu", generate_password_hash("Student@123"), "student"),
    ]
    db.executemany(
        "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
        users,
    )

    teacher_id = db.execute(
        "SELECT id FROM users WHERE email = ?", ("teacher@quizflow.edu",)
    ).fetchone()["id"]
    alex_id = db.execute(
        "SELECT id FROM users WHERE email = ?", ("alex@student.edu",)
    ).fetchone()["id"]
    maya_id = db.execute(
        "SELECT id FROM users WHERE email = ?", ("maya@student.edu",)
    ).fetchone()["id"]
    liam_id = db.execute(
        "SELECT id FROM users WHERE email = ?", ("liam@student.edu",)
    ).fetchone()["id"]

    # 2. Seed Quizzes with Questions and 4 Answer Options each
    quiz_specs = [
        {
            "title": "Python Fundamentals & Data Structures",
            "description": "Assess your understanding of Python core syntax, lists, dictionaries, tuples, and time complexity.",
            "duration_minutes": 10,
            "questions": [
                {
                    "text": "Which built-in Python data structure is ordered, mutable, and allows duplicate elements?",
                    "options": ["Tuple", "Set", "List", "Frozenset"],
                    "correct": 2,
                },
                {
                    "text": "What is the average-case time complexity of looking up a key in a Python dictionary?",
                    "options": ["O(1)", "O(log n)", "O(n)", "O(n log n)"],
                    "correct": 0,
                },
                {
                    "text": "What does the expression `len({1, 2, 2, 3, 3, 3})` evaluate to in Python?",
                    "options": ["6", "3", "2", "Raises TypeError"],
                    "correct": 1,
                },
                {
                    "text": "Which keyword is used to define an anonymous inline function in Python?",
                    "options": ["def", "func", "lambda", "inline"],
                    "correct": 2,
                },
                {
                    "text": "Which method adds a single element to the end of a Python list?",
                    "options": ["extend()", "append()", "insert()", "push()"],
                    "correct": 1,
                },
            ],
        },
        {
            "title": "Web Development: HTML, CSS & HTTP",
            "description": "Test your knowledge of semantic HTML5, responsive CSS layouts, and HTTP status codes.",
            "duration_minutes": 8,
            "questions": [
                {
                    "text": "Which HTTP status code indicates that a resource was successfully created?",
                    "options": ["200 OK", "201 Created", "204 No Content", "301 Moved Permanently"],
                    "correct": 1,
                },
                {
                    "text": "Which CSS property controls the alignment of flex items along the main axis?",
                    "options": ["align-items", "flex-direction", "justify-content", "grid-template"],
                    "correct": 2,
                },
                {
                    "text": "Which HTML element is most semantically appropriate for the main navigation links of a page?",
                    "options": ["<section>", "<nav>", "<aside>", "<header>"],
                    "correct": 1,
                },
                {
                    "text": "Which HTTP method is idempotent and typically used to update or replace an entire resource?",
                    "options": ["POST", "CONNECT", "PUT", "TRACE"],
                    "correct": 2,
                },
            ],
        },
        {
            "title": "Relational Databases & SQL Mastery",
            "description": "Evaluate your skills in SQL joins, primary/foreign keys, normalization, and transactions.",
            "duration_minutes": 12,
            "questions": [
                {
                    "text": "Which SQL clause is used to filter aggregated groups created by GROUP BY?",
                    "options": ["WHERE", "HAVING", "ORDER BY", "DISTINCT"],
                    "correct": 1,
                },
                {
                    "text": "What does ON DELETE CASCADE do on a foreign key constraint?",
                    "options": [
                        "Prevents deletion of the parent row",
                        "Sets the child foreign key to NULL",
                        "Automatically deletes matching child rows when the parent row is deleted",
                        "Duplicates the parent row into an archive table",
                    ],
                    "correct": 2,
                },
                {
                    "text": "Which JOIN returns all rows from the left table and matched rows from the right table?",
                    "options": ["INNER JOIN", "LEFT JOIN", "CROSS JOIN", "SELF JOIN"],
                    "correct": 1,
                },
                {
                    "text": "Which normal form eliminates transitive dependencies of non-key attributes?",
                    "options": ["First Normal Form (1NF)", "Second Normal Form (2NF)", "Third Normal Form (3NF)", "Unnormalized Form"],
                    "correct": 2,
                },
                {
                    "text": "In SQLite, which command enables enforcement of foreign key constraints?",
                    "options": [
                        "PRAGMA foreign_keys = ON;",
                        "SET FOREIGN_KEYS = TRUE;",
                        "ALTER DATABASE ENABLE FK;",
                        "PRAGMA check_constraints = 1;",
                    ],
                    "correct": 0,
                },
            ],
        },
    ]

    quiz_ids = []
    quiz_question_options = {}  # quiz_id -> list of (question_id, [option_ids], correct_option_id)

    for q_idx, qspec in enumerate(quiz_specs):
        created_ts = _iso_utc(now - timedelta(days=5 - q_idx))
        cur = db.execute(
            """
            INSERT INTO quizzes (title, description, duration_minutes, teacher_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (qspec["title"], qspec["description"], qspec["duration_minutes"], teacher_id, created_ts, created_ts),
        )
        quiz_id = cur.lastrowid
        quiz_ids.append(quiz_id)
        quiz_question_options[quiz_id] = []

        for q_order, qdata in enumerate(qspec["questions"], start=1):
            q_cur = db.execute(
                """
                INSERT INTO questions (quiz_id, question_text, question_order, marks)
                VALUES (?, ?, ?, 1)
                """,
                (quiz_id, qdata["text"], q_order),
            )
            question_id = q_cur.lastrowid
            option_ids = []
            correct_opt_id = None
            for opt_order, opt_text in enumerate(qdata["options"], start=1):
                is_corr = 1 if (opt_order - 1) == qdata["correct"] else 0
                o_cur = db.execute(
                    """
                    INSERT INTO answer_options (question_id, option_text, option_order, is_correct)
                    VALUES (?, ?, ?, ?)
                    """,
                    (question_id, opt_text, opt_order, is_corr),
                )
                option_ids.append(o_cur.lastrowid)
                if is_corr:
                    correct_opt_id = o_cur.lastrowid
            quiz_question_options[quiz_id].append((question_id, option_ids, correct_opt_id))

    # 3. Seed realistic completed attempts & results
    def record_completed_attempt(student_id: int, quiz_id: int, correct_mask: list[bool], days_ago: float):
        started = now - timedelta(days=days_ago, minutes=6)
        completed = now - timedelta(days=days_ago)
        att_cur = db.execute(
            """
            INSERT INTO quiz_attempts (quiz_id, student_id, started_at, submitted_at, status)
            VALUES (?, ?, ?, ?, 'submitted')
            """,
            (quiz_id, student_id, _iso_utc(started), _iso_utc(completed)),
        )
        attempt_id = att_cur.lastrowid

        q_items = quiz_question_options[quiz_id]
        total_q = len(q_items)
        correct_count = 0

        for idx, (question_id, option_ids, correct_opt_id) in enumerate(q_items):
            choose_correct = correct_mask[idx] if idx < len(correct_mask) else True
            if choose_correct:
                selected_id = correct_opt_id
                is_corr = 1
                correct_count += 1
            else:
                wrong_choices = [oid for oid in option_ids if oid != correct_opt_id]
                selected_id = wrong_choices[0]
                is_corr = 0

            db.execute(
                """
                INSERT INTO attempt_answers (attempt_id, question_id, selected_option_id, is_correct)
                VALUES (?, ?, ?, ?)
                """,
                (attempt_id, question_id, selected_id, is_corr),
            )

        incorrect_count = total_q - correct_count
        pct = round((correct_count / total_q) * 100, 1) if total_q else 0.0
        db.execute(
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
                total_q,
                correct_count,
                incorrect_count,
                total_q,
                correct_count,
                pct,
                _iso_utc(completed),
            ),
        )

    # Quiz 0 (Python): Maya (5/5 = 100%), Liam (4/5 = 80%). Alex has NOT taken it yet.
    record_completed_attempt(maya_id, quiz_ids[0], [True, True, True, True, True], days_ago=3.2)
    record_completed_attempt(liam_id, quiz_ids[0], [True, False, True, True, True], days_ago=2.8)

    # Quiz 1 (Web Dev): Alex (3/4 = 75%), Maya (4/4 = 100%), Liam (2/4 = 50%)
    record_completed_attempt(alex_id, quiz_ids[1], [True, True, False, True], days_ago=2.0)
    record_completed_attempt(maya_id, quiz_ids[1], [True, True, True, True], days_ago=1.5)
    record_completed_attempt(liam_id, quiz_ids[1], [False, True, False, True], days_ago=1.2)

    # Quiz 2 (SQL): Liam (4/5 = 80%). Alex & Maya have NOT taken it yet.
    record_completed_attempt(liam_id, quiz_ids[2], [True, True, True, False, True], days_ago=0.6)

    db.commit()
