FROM python:3.12.16-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 UV_PYTHON_DOWNLOADS=never
WORKDIR /app
RUN pip install --no-cache-dir uv==0.13.15
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations
RUN groupadd --system growth && useradd --system --gid growth growth
USER growth
EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"]
