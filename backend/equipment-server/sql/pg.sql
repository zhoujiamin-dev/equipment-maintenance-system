CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS knowledge_chunk (
 id bigserial PRIMARY KEY, source text, content text, embedding vector(512), device_type text
);
