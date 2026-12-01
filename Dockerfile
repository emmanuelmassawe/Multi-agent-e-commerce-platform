FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=8
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/clos/__init__.py ./src/clos/__init__.py
RUN --mount=type=cache,target=/root/.cache/pip pip install .
COPY src ./src
COPY prompts ./prompts
RUN pip install --no-deps --force-reinstall .
RUN useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 8000
CMD ["uvicorn", "clos.apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

