# Stage 5's tools: the history's maker, the nightly steps as a plain script, the timed report, the readers.
FROM python:3.14.10-slim
WORKDIR /pipelines
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && pip freeze > /requirements.lock
