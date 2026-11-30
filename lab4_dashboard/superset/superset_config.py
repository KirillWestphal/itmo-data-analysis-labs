"""Настройки локального Superset для дашборда (только для своего ПК)."""
import os

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]
FEATURE_FLAGS = {"DASHBOARD_NATIVE_FILTERS": True}
WTF_CSRF_ENABLED = True
BABEL_DEFAULT_LOCALE = "ru"
LANGUAGES = {
    "ru": {"flag": "ru", "name": "Русский"},
    "en": {"flag": "us", "name": "English"},
}
