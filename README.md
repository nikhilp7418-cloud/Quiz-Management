# QuizFlow — Quiz Management System

A full-stack **Quiz Management System** built with **Python Flask**, **SQLite**, **HTML5**, **CSS3**, and **Vanilla JavaScript**. Teachers can create, edit, and manage timed multiple-choice quizzes and analyze student participation, while students can attend available quizzes with a live countdown timer, submit answers once, and view instant evaluation reports and performance charts.

## Project Structure

```text
quiz-management-system/
├── app.py                     # Flask application factory, CSRF & error handlers
├── config.py                  # App configuration & SQLite database path
├── requirements.txt           # Python dependencies
├── database/
│   ├── __init__.py
│   ├── db.py                  # SQLite schema & connection management
│   └── seed.py                # Initial demo users, quizzes, and sample results
├── routes/
│   ├── __init__.py
│   ├── auth.py                # Registration, login, logout, role redirects
│   ├── teacher.py             # Teacher dashboard, quiz CRUD, student analytics
│   └── student.py             # Student dashboard, timed quiz runner, auto-grading
├── utils/
│   ├── __init__.py
│   ├── decorators.py          # Authentication & role-based access control
│   └── validators.py          # Server-side input validation helpers
├── templates/                 # Jinja2 HTML templates (auth, teacher, student, errors)
├── static/
│   ├── css/style.css          # Responsive educational dashboard theme
│   └── js/
│       ├── charts.js          # Canvas charts (bar, line, doughnut)
│       ├── main.js            # Sidebar toggle, alerts, confirmations
│       ├── quiz_builder.js    # Dynamic 4-option MCQ builder for teachers
│       └── quiz_timer.js      # Live countdown timer, navigation & autosave
└── tests/
    └── test_app.py            # Automated pytest suite
```

## Key Features

- **Role-Based Authentication**: Secure registration and login (`werkzeug.security` password hashing + CSRF protection) with strict `teacher` and `student` role isolation.
- **Teacher Dashboard**: Create/edit/delete quizzes, add multiple-choice questions with 4 options, set correct answers and quiz duration, and inspect student scores and participation charts.
- **Student Dashboard**: Browse available quizzes, start/resume timed attempts, navigate questions via Previous/Next or the Question Palette, autosave selections, and auto-submit when the countdown timer expires.
- **Automatic Evaluation & Results Dashboard**: Immediate scoring displaying student name, quiz name, total questions, correct/incorrect counts, total marks, percentage, completion date, breakdown chart, and full question-by-question answer review.
- **Security & Integrity**: Correct answers are never sent to the client during an active quiz, and SQLite constraints + server checks prevent duplicate quiz submissions.

## Getting Started Locally

1. **Navigate to the project directory**:
   ```powershell
   cd "C:\Users\Nikhil P\.gemini\antigravity\scratch\quiz-management-system"
   ```

2. **Activate the virtual environment** (already created with dependencies installed):
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```
   *(Or install dependencies into a fresh environment with `pip install -r requirements.txt`.)*

3. **Run the application**:
   ```powershell
   python app.py
   ```
   Open your browser to **http://127.0.0.1:5000**

4. **Run automated tests**:
   ```powershell
   pytest -v
   ```

## 24/7 Cloud Deployment (Public Shareable URL)

This project includes `wsgi.py`, `Procfile`, and `render.yaml` so you can host it 24/7 with a public `https://` URL.

### Option A: PythonAnywhere (Recommended for Free Persistent SQLite)
1. Create a free account at [pythonanywhere.com](https://www.pythonanywhere.com/).
2. Upload the `quiz-management-system` folder (or clone it from GitHub into `/home/<username>/quiz-management-system`).
3. Open a Bash console on PythonAnywhere and install dependencies:
   ```bash
   cd ~/quiz-management-system
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```
4. Go to **Web -> Add a new web app -> Manual configuration -> Python 3.12**.
5. Set **Source code** to `/home/<username>/quiz-management-system` and **Virtualenv** to `/home/<username>/quiz-management-system/venv`.
6. Open the **WSGI configuration file** and replace its contents with:
   ```python
   import os, sys
   path = '/home/<username>/quiz-management-system'
   if path not in sys.path:
       sys.path.insert(0, path)
   os.environ['SECRET_KEY'] = 'replace-with-a-long-random-secret-key'
   from wsgi import application
   ```
7. Click **Reload** — your 24/7 public URL `https://<username>.pythonanywhere.com` is live!

### Option B: Render (One-Click via GitHub + `render.yaml`)
1. Push this folder to a GitHub repository.
2. On [render.com](https://render.com/), choose **New -> Blueprint** (or **Web Service**) and connect your repository.
3. Render automatically reads `render.yaml` (`pip install -r requirements.txt` and `gunicorn wsgi:application --bind 0.0.0.0:$PORT`).
4. Note: Render's free instance uses ephemeral storage, so SQLite resets on redeploy/spin-down unless you attach a persistent disk and point `DATABASE_PATH` to it.

## Sample Login Credentials

| Role | Name | Email | Password |
| :--- | :--- | :--- | :--- |
| **Teacher** | Dr. Sarah Jenkins | `teacher@quizflow.edu` | `Teacher@123` |
| **Student** | Alex Rivera | `alex@student.edu` | `Student@123` |
| **Student** | Maya Patel | `maya@student.edu` | `Student@123` |
| **Student** | Liam Chen | `liam@student.edu` | `Student@123` |
