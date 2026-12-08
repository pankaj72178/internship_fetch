# Web container: read-only API. It has NO API key - do not pass ANTHROPIC_API_KEY to it.
# The database is not baked into the image: mount the collector's data folder
# read-only at /data (see README).
FROM python:3.12-slim
RUN useradd -m app
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY schema.py store.py app.py ./
ENV DB_PATH=/data/internships.db \
    PYTHONDONTWRITEBYTECODE=1
USER app
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
