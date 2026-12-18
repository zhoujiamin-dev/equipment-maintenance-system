from fastapi import FastAPI
from pydantic import BaseModel, Field
from sentence_transformers import SentenceTransformer, CrossEncoder

app = FastAPI()
encoder = SentenceTransformer("BAAI/bge-small-zh-v1.5")
reranker = CrossEncoder("BAAI/bge-reranker-base")


class Batch(BaseModel):
    texts: list[str] = Field(min_length=1)


class Rank(Batch):
    query: str


@app.post("/embed")
def embed(batch: Batch):
    return {"vectors": encoder.encode(batch.texts, normalize_embeddings=True).tolist()}


@app.post("/rerank")
def rerank(batch: Rank):
    return {"scores": reranker.predict([(batch.query,t) for t in batch.texts]).tolist()}
