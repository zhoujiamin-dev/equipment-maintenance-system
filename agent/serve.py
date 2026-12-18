"""Use the selector event loop required by async psycopg on Windows."""
import asyncio
import os
import sys

import uvicorn

if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    config = uvicorn.Config("agent.main:app", host=os.getenv("AGENT_BIND","127.0.0.1"),
                            port=int(os.getenv("AGENT_PORT","8000")))
    asyncio.run(uvicorn.Server(config).serve())
