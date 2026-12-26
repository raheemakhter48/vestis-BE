FROM python:3.14-slim
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 VESTIS_ENV=production
COPY requirements.txt .
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
USER 10001:10001
CMD ["uvicorn","backend.app.main:app","--host","0.0.0.0","--port","8061","--no-access-log"]
