"""Persist postings at index time. Only top candidates cross the PG boundary."""
from collections import Counter
import asyncio
import json
import os

import psycopg


async def prepare(db):
    await db.execute("""CREATE INDEX IF NOT EXISTS maintenance_cosine
        ON maintenance_v2 USING hnsw (embedding vector_cosine_ops)""")
    await db.execute("""CREATE INDEX IF NOT EXISTS maintenance_scope
        ON maintenance_v2 ((doc->>'kind'), (doc->>'model'), (doc->>'version'))""")
    await db.execute("""CREATE TABLE IF NOT EXISTS maintenance_terms(
        term text,source text,chunk int,tf int NOT NULL,dl int NOT NULL,
        PRIMARY KEY(term,source,chunk),
        FOREIGN KEY(source,chunk) REFERENCES maintenance_v2(source,chunk) ON DELETE CASCADE)""")
    await db.execute("""CREATE INDEX IF NOT EXISTS maintenance_terms_doc
        ON maintenance_terms(source,chunk)""")
    await db.execute("""CREATE TABLE IF NOT EXISTS maintenance_statistics(
        term text PRIMARY KEY,idf float8 NOT NULL,avgdl float8 NOT NULL)""")


async def update_terms(db, tokenize, changed):
    # Also backfill pre-V2.5 documents without calling the embedding service again.
    missing=await (await db.execute("""SELECT source,chunk,doc->>'text' FROM maintenance_v2 m
        WHERE NOT EXISTS (SELECT 1 FROM maintenance_terms t
                          WHERE t.source=m.source AND t.chunk=m.chunk)""")).fetchall()
    if not missing and not changed:
        return
    async with db.cursor() as cur:
        for source,chunk,body in missing:
            terms=Counter(tokenize(body))
            if not terms:
                continue
            length=sum(terms.values())
            await cur.executemany("INSERT INTO maintenance_terms VALUES (%s,%s,%s,%s,%s)",
                                  [(t,source,chunk,n,length) for t,n in terms.items()])
    await db.execute("DELETE FROM maintenance_statistics")
    await db.execute("""INSERT INTO maintenance_statistics
        WITH corpus AS (SELECT count(*) AS n,avg(dl) AS avgdl
                        FROM (SELECT DISTINCT source,chunk,dl FROM maintenance_terms) docs)
        SELECT term, ln(1+(n-count(*)+0.5)/(count(*)+0.5)), avgdl
        FROM maintenance_terms CROSS JOIN corpus GROUP BY term,n,avgdl""")


SCOPE = """
    (%(kind)s::text='' OR m.doc->>'kind' IN ('通用','轴承',%(kind)s))
    AND (m.doc->>'model'='' OR m.doc->>'model'=%(model)s)
    AND (%(version)s::text='' OR m.doc->>'version'=%(version)s)
"""
LEXICAL = """
    SELECT m.doc FROM maintenance_terms t JOIN maintenance_statistics s USING(term)
    JOIN maintenance_v2 m ON m.source=t.source AND m.chunk=t.chunk
    WHERE t.term=ANY(%(terms)s::text[]) AND """+SCOPE+"""
    GROUP BY m.source,m.chunk
    ORDER BY sum(s.idf*t.tf*2.5/(t.tf+1.5*(0.25+0.75*t.dl/s.avgdl))) DESC,
             m.source,m.chunk LIMIT 50"""
DENSE = "SELECT m.doc FROM maintenance_v2 m WHERE "+SCOPE+" ORDER BY m.embedding <=> %(vector)s::vector LIMIT 50"


async def candidates(query, terms, kind, model, version, service):
    params=dict(kind=kind or "",model=model or "",version=version or "")
    async def read(statement, values):
        async with await psycopg.AsyncConnection.connect(os.environ["KNOWLEDGE_URL"],connect_timeout=4) as db:
            await db.execute("SET LOCAL statement_timeout='5s'")
            if statement==DENSE:
                await db.execute("SET LOCAL hnsw.ef_search=100")
            return [row[0] for row in await (await db.execute(statement,values)).fetchall()]

    async def semantic():
        response=await service("/embed",{"texts":[query]})
        return await read(DENSE,dict(params,vector=json.dumps(response["vectors"][0])))

    tasks=[asyncio.create_task(read(LEXICAL,dict(params,terms=sorted(set(terms))))),
           asyncio.create_task(semantic())]
    try:
        return await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
