"""Fetch pinned public model assets and verify Hub blob hashes before use."""
import hashlib
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import httpx

REVISIONS = {
    "bge-small-zh-v1.5": "7999e1d3359715c523056ef9478215996d62a620",
    "bge-reranker-base": "2cfc18c9415c912f9d8155881c133215df768a70",
}
ASSETS = {"model.safetensors","config.json","1_Pooling/config.json","modules.json",
          "config_sentence_transformers.json","sentence_bert_config.json","special_tokens_map.json",
          "tokenizer.json","tokenizer_config.json","vocab.txt","sentencepiece.bpe.model"}


def verify(p,info):
    if not p.is_file() or p.stat().st_size!=info["size"]:
        return False
    if "lfs" in info:
        with p.open("rb") as f:
            return hashlib.file_digest(f,"sha256").hexdigest()==info["lfs"]["sha256"]
    return hashlib.sha1(f"blob {info['size']}\0".encode()+p.read_bytes()).hexdigest()==info["blobId"]


def fetch(item):
    name,revision,info=item
    file=info["rfilename"]
    dest=Path(os.environ["MODEL_DIR"])/name/file
    dest.parent.mkdir(parents=True,exist_ok=True)
    if verify(dest,info):
        return
    tmp=dest.with_name(dest.name+".partial")
    urls=[f"https://huggingface.co/BAAI/{name}/resolve/{revision}/{file}",
          f"https://modelscope.cn/models/BAAI/{name}/resolve/master/{file}"]
    for attempt in range(4):
        try:
            with httpx.stream("GET",urls[attempt%2],follow_redirects=True,timeout=45) as response:
                response.raise_for_status()
                with tmp.open("wb") as out:
                    for buf in response.iter_bytes(1024*1024):
                        out.write(buf)
            if verify(tmp,info):
                tmp.replace(dest)
                print(name,file,"verified",flush=True)
                return
        except httpx.HTTPError as exc:
            print(name,file,type(exc).__name__,flush=True)
        time.sleep(1+attempt)
    raise RuntimeError(f"Could not verify {name}/{file}")


if __name__=="__main__":
    jobs=[]
    for name,revision in REVISIONS.items():
        url=f"https://huggingface.co/api/models/BAAI/{name}/revision/{revision}?blobs=true"
        payload=httpx.get(url,timeout=30).raise_for_status().json()
        if payload["sha"]!=revision:
            raise ValueError("Unexpected revision")
        jobs.extend((name,revision,info) for info in payload["siblings"] if info["rfilename"] in ASSETS)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch,jobs))
