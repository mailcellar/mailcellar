"""
Drive `mailcellar mcp` with the MCP Python SDK's stdio client, for
test_mcp.py's opt-in test: python mcp_client.py PYTHON DATA. Runs in an
environment of its own (uv run --with mcp), never mailcellar's; prints
what it found as one JSON object.
"""

import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main(python: str, data: str) -> None:
    server = StdioServerParameters(
        command=python, args=["-m", "mailcellar.cli", "mcp", "--data", data]
    )
    async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        listed = await session.list_tools()
        found = await session.call_tool("search", {"query": "invoice"})
        hits = json.loads(found.content[0].text)
        one = await session.call_tool("read_message", {"account": "a@", "id": "m1"})
        message = json.loads(one.content[0].text)
    print(
        json.dumps(
            {
                "tools": [t.name for t in listed.tools],
                "matches": hits["matches"],
                "subject": message["headers"]["Subject"],
            }
        )
    )


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:3]))
