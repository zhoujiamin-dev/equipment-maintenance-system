"""Pool once per ASGI worker, bind the session lock to its checkpoint connection."""
import os
import asyncio
from contextlib import asynccontextmanager
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver


class BusySession(Exception):
    pass


pool = None


@asynccontextmanager
async def lifespan(app):
    global pool
    dsn = os.getenv("CHECKPOINT_URL")
    if not dsn:
        yield
        return
    async with AsyncConnectionPool(dsn, open=False, min_size=1,
            max_size=max(1,int(os.getenv("MAX_ACTIVE","8"))), timeout=5,
            kwargs={"autocommit":True, "prepare_threshold":0, "row_factory":dict_row}) as connections:
        async with connections.connection() as conn:
            # A blocking SELECT holds a snapshot that CREATE INDEX CONCURRENTLY may wait on.
            async with asyncio.timeout(45):
                while True:
                    row = await (await conn.execute("SELECT pg_try_advisory_lock(724033) AS locked")).fetchone()
                    if row["locked"]:
                        break
                    await asyncio.sleep(0.2)
            try:
                await AsyncPostgresSaver(conn).setup()
            finally:
                await conn.execute("SELECT pg_advisory_unlock(724033)")
        pool = connections
        try:
            yield
        finally:
            pool = None


@asynccontextmanager
async def checkpoint(key):
    if pool is None:
        if os.getenv("CHECKPOINT_URL"):
            raise RuntimeError("Checkpoint pool is not ready")
        async with AsyncSqliteSaver.from_conn_string(os.getenv("CHECKPOINT_FILE","sessions.sqlite")) as saver:
            yield saver
        return
    async with pool.connection() as conn:
        row = await (await conn.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,25)) AS locked",(key,))).fetchone()
        if not row["locked"]:
            raise BusySession()
        try:
            yield AsyncPostgresSaver(conn)
        finally:
            try:
                await conn.execute("SELECT pg_advisory_unlock(hashtextextended(%s,25))",(key,))
            except BaseException:
                await conn.close()
                raise
