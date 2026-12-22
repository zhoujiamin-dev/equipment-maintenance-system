"""Isolated pgvector schema + real BGE services. Does not modify the live index."""
import asyncio
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import json
import shutil

import psycopg
from psycopg.conninfo import make_conninfo
from psycopg import sql

from agent.retrieval import ROOT, index, search, model_service, tokens
from agent import hybrid


async def verify():
    if not __debug__ or os.getenv("LAB_DISPOSABLE") != "yes" or not os.getenv("BGE_URL"):
        raise RuntimeError("Set LAB_DISPOSABLE=yes with a dedicated PostgreSQL DB and BGE_URL")
    base = os.environ["KNOWLEDGE_URL"]
    schema = "test_" + uuid4().hex
    name = sql.Identifier(schema)
    async with await psycopg.AsyncConnection.connect(base, autocommit=True) as conn:
        await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        await conn.execute(sql.SQL("CREATE SCHEMA {}").format(name))
        try:
            os.environ["KNOWLEDGE_URL"] = make_conninfo(base, options=f"-csearch_path={schema},public")
            await conn.execute(sql.SQL("SET search_path TO {},public").format(name))

            async def rows():
                result = await conn.execute("SELECT source,chunk,xmin::text,vector_dims(embedding) FROM maintenance_v2 ORDER BY 1,2")
                return await result.fetchall()

            with TemporaryDirectory() as tmp:
                src = Path(tmp)
                for file in ROOT.glob("*.txt"):
                    shutil.copyfile(file, src/file.name)
                await index(src)
                initial = await rows()
                assert len(initial) >= 3 and all(r[3]==512 for r in initial)
                assert (await (await conn.execute(
                    "SELECT indexdef FROM pg_indexes WHERE schemaname=%s AND indexname='maintenance_cosine'",
                    (schema,))).fetchone())[0].find("USING hnsw") >= 0
                async def term_count():
                    return (await (await conn.execute(
                        "SELECT count(*) FROM maintenance_terms WHERE source='pump_fault.txt'")).fetchone())[0]
                postings = await term_count()
                assert postings > 0
                await conn.execute("DELETE FROM maintenance_terms WHERE source='pump_fault.txt'")
                await index(src)
                assert await term_count() == postings
                assert await rows() == initial
                hits = await search("水泵压力不足，流量下降","水泵")
                assert hits and hits[0]["source"]=="pump_fault.txt"
                (src/"motor_fault.json").write_text(json.dumps({"model":"M-100","version":"r2"}))
                (src/"pump_fault.txt").unlink()
                await index(src)
                updated = await rows()
                assert await term_count() == 0
                assert not any(r[0]=="pump_fault.txt" for r in updated)
                assert next(r for r in initial if r[0]=="bearing_fault.txt") in updated
                assert not await search("电机温度升高","电机","M-200","r2")
                motor = await search("电机温度升高","电机","M-100","r2")
                assert len(motor)==1 and motor[0]["version"]=="r2"
                print("BGE 512, rerank, incremental skip, update, deletion, version and model checks passed")
                # Exercise candidate limits with duplicated content, not a relevance benchmark.
                await conn.execute("""INSERT INTO maintenance_v2
                    SELECT 'synthetic-' || n, m.chunk, m.checksum,
                           jsonb_set(m.doc,'{source}',to_jsonb('synthetic-' || n)),m.embedding
                    FROM maintenance_v2 m CROSS JOIN generate_series(1,1000) n
                    WHERE m.source='motor_fault.txt' AND m.chunk=0""")
                async with conn.transaction():
                    await hybrid.update_terms(conn,tokens,True)
                await conn.execute("ANALYZE maintenance_v2")
                query = "电机温度升高"
                ranks = await hybrid.candidates(query,tokens(query),"电机","M-100","r2",model_service)
                assert len(ranks[0])==50 and 0<len(ranks[1])<=50
                assert all(row["model"]=="M-100" and row["version"]=="r2" for group in ranks for row in group)
                other = await hybrid.candidates(query,tokens(query),"电机","M-200","r2",model_service)
                assert not any(other)
                print("1000 synthetic copies, lexical and semantic counts:",list(map(len,ranks)))
        finally:
            os.environ["KNOWLEDGE_URL"] = base
            await conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(name))


if __name__=="__main__":
    if sys.platform=="win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(verify())
