# Stage 6's tools: the page server, the history's maker, the timed questions and the reader of sales.
FROM python:3.14.10-slim
WORKDIR /data
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && pip freeze > /requirements.lock
