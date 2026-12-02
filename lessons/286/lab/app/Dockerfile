# The app with everything it needs but the kernel: Python, its libraries, its own files.
FROM python:3.14.10-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY tickets tickets
COPY tests tests
ARG VERSION=dev
ENV APP_VERSION=$VERSION
EXPOSE 8000
CMD ["uvicorn", "tickets.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
