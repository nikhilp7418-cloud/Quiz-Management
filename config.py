import os
import tempfile

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def _default_database_path() -> str:
    if os.environ.get("VERCEL"):
        return os.path.join(tempfile.gettempdir(), "quiz_system.db")
    return os.path.join(BASE_DIR, "database", "quiz_system.db")


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "quizflow-dev-secret-key-change-in-prod")
    DATABASE_PATH = os.environ.get("DATABASE_PATH", _default_database_path())
    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    TESTING = False


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
