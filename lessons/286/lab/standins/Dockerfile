# Stand-ins for the card company and the email company. Not real services.
FROM python:3.14.10-slim
WORKDIR /srv
RUN pip install --no-cache-dir fastapi==0.165.0 uvicorn==0.54.0
COPY standin.py .
CMD ["uvicorn", "standin:app", "--host", "0.0.0.0", "--port", "9000", "--no-access-log"]
