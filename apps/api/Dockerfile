FROM python:3.12-slim AS builder

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON=/usr/local/bin/python3.12 \
    UV_PROJECT_ENVIRONMENT=/opt/venv

RUN pip install --no-cache-dir uv==0.13.9

WORKDIR /opt/drop
COPY pyproject.toml uv.lock ./
COPY packages ./packages
COPY apps/api/pyproject.toml ./apps/api/pyproject.toml
# --locked: install exactly what uv.lock says, or fail if it is out of date.
RUN uv sync --locked --no-editable --package drop-api

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/opt/drop/apps/api \
    DROP_ENV=prod \
    DJANGO_SETTINGS_MODULE=setup.settings.production \
    LOCAL_STORAGE_ROOT=/data/uploads

# /opt/drop stays intact when Cloud Build mounts the source over /workspace.
WORKDIR /opt/drop/apps/api
COPY --from=builder /opt/venv /opt/venv
COPY apps/api ./
# The API checks uploads with the same schema the site uses.
COPY contracts /opt/drop/contracts
RUN python -m compileall -q . && mkdir -p /data/uploads

EXPOSE 8080
# Nothing else may run here: every instance repeats this command when it starts, with a
# person waiting. Installs belong to the build, and migrations to the deploy pipeline.
CMD ["gunicorn", "-c", "gunicorn.conf.py", "setup.wsgi:application"]
