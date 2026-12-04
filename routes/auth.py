from urllib.parse import urlparse
from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from database.db import get_db
from utils.validators import validate_registration

auth_bp = Blueprint("auth", __name__)


def _redirect_for_role(role: str):
    if role == "teacher":
        return redirect(url_for("teacher.dashboard"))
    return redirect(url_for("student.dashboard"))


def _is_safe_redirect(target: str | None) -> bool:
    if not target:
        return False
    parsed = urlparse(target)
    return parsed.scheme == "" and parsed.netloc == "" and target.startswith("/")


@auth_bp.route("/")
def index():
    if g.user is not None:
        return _redirect_for_role(g.user["role"])
    return redirect(url_for("auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return _redirect_for_role(g.user["role"])

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        next_url = request.form.get("next") or request.args.get("next")

        if not email or not password:
            flash("Please enter both your email address and password.", "danger")
            return render_template("auth/login.html", email=email), 400

        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid email address or password. Please try again.", "danger")
            return render_template("auth/login.html", email=email), 401

        csrf_token = session.get("_csrf_token")
        session.clear()
        if csrf_token:
            session["_csrf_token"] = csrf_token
        session["user_id"] = user["id"]
        session["role"] = user["role"]

        flash(f"Welcome back, {user['full_name']}!", "success")
        if _is_safe_redirect(next_url):
            if (user["role"] == "teacher" and next_url.startswith("/teacher")) or (
                user["role"] == "student" and next_url.startswith("/student")
            ):
                return redirect(next_url)
        return _redirect_for_role(user["role"])

    return render_template("auth/login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return _redirect_for_role(g.user["role"])

    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""
        role = (request.form.get("role") or "student").strip().lower()

        errors = validate_registration(full_name, email, password, confirm_password, role)
        db = get_db()

        if not errors:
            existing = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            if existing is not None:
                errors.append("An account with this email address already exists.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return (
                render_template(
                    "auth/register.html",
                    full_name=full_name,
                    email=email,
                    role=role,
                ),
                400,
            )

        pw_hash = generate_password_hash(password)
        cur = db.execute(
            "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            (full_name, email, pw_hash, role),
        )
        db.commit()

        csrf_token = session.get("_csrf_token")
        session.clear()
        if csrf_token:
            session["_csrf_token"] = csrf_token
        session["user_id"] = cur.lastrowid
        session["role"] = role

        flash("Account created successfully! Welcome to QuizFlow.", "success")
        return _redirect_for_role(role)

    return render_template("auth/register.html", role="student")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("auth.login"))
