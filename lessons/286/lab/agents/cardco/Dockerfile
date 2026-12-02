# Stage 7's stand-ins for the card company and the email company: the lab's standins/standin.py, unchanged,
# and cardco.py, which gives a refund a key (see its docstring). Built from the lab's folder: the context is lab/.
FROM python:3.14.10-slim
WORKDIR /srv
RUN pip install --no-cache-dir fastapi==0.165.0 uvicorn==0.54.0
COPY standins/standin.py agents/cardco/cardco.py ./
CMD ["uvicorn", "cardco:app", "--host", "0.0.0.0", "--port", "9000", "--no-access-log"]
