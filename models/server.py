import os
from pathlib import Path
from fastapi import FastAPI
from pydantic import BaseModel, Field
from sentence_transformers import SentenceTransformer, CrossEncoder

app = FastAPI()
def asset(name):
    if os.getenv("MODEL_DIR"):
        return str(Path(os.environ["MODEL_DIR"])/name)
    return "BAAI/"+name


encoder = SentenceTransformer(asset("bge-small-zh-v1.5"))
reranker = CrossEncoder(asset("bge-reranker-base"))


@app.get("/health")
def health():
    return {"status":"up"}


class Batch(BaseModel):
    texts: list[str] = Field(min_length=1)


class Rank(Batch):
    query: str


@app.post("/embed")
def embed(batch: Batch):
    return {"vectors": encoder.encode(batch.texts, normalize_embeddings=True).tolist()}


@app.post("/rerank")
def rerank(batch: Rank):
    return {"scores": reranker.predict([(batch.query,t) for t in batch.texts]).reshape(-1).tolist()}
