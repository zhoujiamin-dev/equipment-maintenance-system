"""Two independent pools on one empty PostgreSQL schema, then competing session claims."""
import asyncio
import os
import sys
from uuid import uuid4
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import importlib.util
from agent import runtime


async def verify():
    if os.environ.get("LAB_DISPOSABLE")!="yes" or not __debug__:
        raise RuntimeError("Use a disposable checkpoint database")
    dsn=os.environ["CHECKPOINT_URL"]
    schema="sessions_"+uuid4().hex
    spec=importlib.util.spec_from_file_location("second_worker", runtime.__file__)
    peer=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(peer)
    async with await psycopg.AsyncConnection.connect(dsn,autocommit=True) as db:
        await db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            os.environ["CHECKPOINT_URL"]=make_conninfo(dsn, options=f"-csearch_path={schema}")
            a,b=runtime.lifespan(None),peer.lifespan(None)
            await asyncio.gather(a.__aenter__(),b.__aenter__())
            try:
                async with runtime.checkpoint("actor:device:session"):
                    try:
                        async with peer.checkpoint("actor:device:session"):
                            raise AssertionError("double allocation")
                    except peer.BusySession:
                        pass
                    async with peer.checkpoint("other"):
                        pass
                async with peer.checkpoint("actor:device:session"):
                    print("parallel bootstrap, exclusive claim and release OK")
            finally:
                await asyncio.gather(a.__aexit__(None,None,None),b.__aexit__(None,None,None))
        finally:
            os.environ["CHECKPOINT_URL"]=dsn
            await db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


if __name__=="__main__":
    if sys.platform=="win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(verify())
