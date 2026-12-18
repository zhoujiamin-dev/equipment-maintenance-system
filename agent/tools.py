import json
import os
from contextlib import asynccontextmanager

import httpx
from jsonschema import validate
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, PositiveInt, TypeAdapter


class Device(BaseModel):
    id: PositiveInt
    equipmentName: str
    model: str | None = None
    equipmentType: str | None
    status: str


class Order(BaseModel):
    id: PositiveInt
    title: str
    status: str


class History(BaseModel):
    id: PositiveInt
    title: str
    result: str | None


class Part(BaseModel):
    name: str
    stock: int


class Created(BaseModel):
    orderId: PositiveInt


outputs = {"get_device_info": Device, "search_maintenance_history": list[History],
           "query_spare_parts": list[Part], "create_repair_order": Created, "get_repair_order": Order}


@asynccontextmanager
async def connect(grant):
    base = os.getenv("JAVA_URL", "http://127.0.0.1:8080")
    async with httpx.AsyncClient(base_url=base, headers={"X-Grant": grant}, timeout=8, trust_env=False) as client:
        async with streamable_http_client(base + "/mcp", http_client=client, terminate_on_close=False) as (r,w,_):
            async with ClientSession(r,w) as session:
                await session.initialize()
                schemas = {t.name: t.inputSchema for t in (await session.list_tools()).tools}

                async def call(name, args):
                    validate(args, schemas[name])
                    response = await session.call_tool(name, args)
                    if response.isError:
                        raise ValueError("工具调用失败")
                    return TypeAdapter(outputs[name]).validate_python(json.loads(response.content[0].text))

                yield client, call, schemas
