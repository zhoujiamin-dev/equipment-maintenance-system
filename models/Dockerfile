FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && pip install --no-cache-dir 'sentence-transformers>=4,<6' fastapi uvicorn
COPY models/server.py .
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8001"]
