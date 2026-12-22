FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=8 PYTHONPATH=/app/src
WORKDIR /app
COPY requirements.lock.txt ./
RUN --mount=type=cache,target=/root/.cache/pip pip install --require-hashes -r requirements.lock.txt
COPY src ./src
COPY prompts ./prompts
COPY alembic.ini ./
COPY migrations ./migrations
COPY scripts ./scripts
RUN useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 8000
STOPSIGNAL SIGTERM
CMD ["uvicorn", "clos.apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

