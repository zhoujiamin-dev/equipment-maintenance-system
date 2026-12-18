FROM python:3.12-slim
WORKDIR /app
COPY agent/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agent/*.py agent/
COPY backend/equipment-server/src/main/resources/knowledge/ knowledge/
ENV KNOWLEDGE_DIR=/app/knowledge AGENT_BIND=0.0.0.0
USER 65534
CMD ["python", "-m", "agent.serve"]
