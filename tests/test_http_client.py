"""A FastMCP client can talk to a FastMCP server over real HTTP.

Every other client test connects in memory, which skips the HTTP transport. That
hid a broken dependency pair: fastmcp 4.2.11 passes `max_sse_event_size` to mcp's
`streamable_http_client`, mcp 2.3.0 does not accept it, and the declared bounds
allowed both. The suite was green while scripts/probe_skills.py could not connect
to any server.
"""
from __future__ import annotations

import asyncio
import socket

import uvicorn
from fastmcp import Client, FastMCP


def test_client_connects_over_http():
    async def go():
        server = FastMCP("http-client-probe")

        @server.tool
        def echo(text: str) -> str:
            return text

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            uv = uvicorn.Server(uvicorn.Config(server.http_app(), log_level="error"))
            task = asyncio.create_task(uv.serve(sockets=[sock]))
            try:
                while not uv.started:
                    assert not task.done(), "server exited before it started"
                    await asyncio.sleep(0.02)
                async with Client(f"http://127.0.0.1:{port}/mcp") as client:
                    result = await client.call_tool("echo", {"text": "hello"})
                    assert result.data == "hello"
            finally:
                uv.should_exit = True
                await task

    asyncio.run(asyncio.wait_for(go(), timeout=30))
