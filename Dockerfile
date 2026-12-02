FROM python:3.11-slim

WORKDIR /code

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN pip install --no-cache-dir \
    fastapi \
    bcrypt==3.2.2 \
    influxdb-client \
    openpyxl \
    passlib \
    psycopg2-binary \
    python-dotenv \
    python-jose \
    sqlalchemy \
    uvicorn

COPY ./app /code/app
