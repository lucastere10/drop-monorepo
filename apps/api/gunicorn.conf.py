import os

bind = f"0.0.0.0:{os.getenv('PORT', '8080')}"

# One process with threads: requests here mostly wait on Postgres and the LLM, and a second
# process would load pandas twice in the same memory. Keep `threads` equal to the Cloud Run
# --concurrency in infra/cloudbuild/api.yaml, so requests queue there and not in here.
workers = 1
worker_class = "gthread"
threads = int(os.getenv("GUNICORN_THREADS", "16"))

# The default (30s) kills a worker in the middle of an LLM call. Same limit as Cloud Run.
timeout = 300

# Load Django before opening the port, so the startup probe only passes when it can answer.
preload_app = True

logconfig_dict = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "setup.json_log.JsonFormatter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "gunicorn.error": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "gunicorn.access": {"handlers": [], "level": "CRITICAL", "propagate": False},
    },
}
