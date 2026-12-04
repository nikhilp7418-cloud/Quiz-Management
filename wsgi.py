from app import app

# WSGI entry point for PythonAnywhere and Gunicorn (gunicorn wsgi:application)
application = app
