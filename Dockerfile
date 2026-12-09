FROM python:3.11-slim-bookworm

RUN apt-get update -y && apt-get install -y make

RUN pip install poetry

RUN mkdir -p /tmp/app
COPY . /tmp/app
WORKDIR /tmp/app

RUN poetry install --with dev --extras codegen
