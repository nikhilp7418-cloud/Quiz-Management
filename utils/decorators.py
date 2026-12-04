from functools import wraps
from flask import abort, flash, g, redirect, request, url_for


def login_required(view):
    """Ensure a user is authenticated before accessing the view."""

    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(**kwargs)

    return wrapped_view


def role_required(required_role: str):
    """Restrict access to users holding the specified role."""

    def decorator(view):
        @wraps(view)
        def wrapped_view(**kwargs):
            if g.user is None:
                flash("Please log in to access this page.", "warning")
                return redirect(url_for("auth.login", next=request.path))
            if g.user["role"] != required_role:
                abort(403)
            return view(**kwargs)

        return wrapped_view

    return decorator
