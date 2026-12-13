FROM python:3.13-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DATA_DIR=/data
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv && uv sync --frozen --no-cache --python /usr/local/bin/python
ENV PATH=/srv/.venv/bin:$PATH
COPY app ./app
# Put the search model in the image, so starting up doesn't depend on downloading it.
RUN python -m app.scripts.fetch_model && useradd --create-home app && mkdir /data && chown app /data
COPY alembic.ini ./
COPY alembic ./alembic
USER app
EXPOSE 8000
# Migrations run first: if one fails, the new version never starts and the old one stays up.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
