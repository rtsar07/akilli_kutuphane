"""Application configuration for Akıllı Kütüphane MVC."""

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "library.db")
VIEWS_DIR = os.path.join(BASE_DIR, "views")
STATIC_DIR = os.path.join(BASE_DIR, "static")

HOST = "127.0.0.1"
PORT = int(os.environ.get("PORT", "8000"))

SESSION_COOKIE_NAME = "akilli_kutuphane_sid"
SESSION_DURATION_HOURS = 48
DEFAULT_LOAN_DAYS = 14
APP_NAME = "Akıllı Kütüphane"
