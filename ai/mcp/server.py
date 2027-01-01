"""Local authenticated MCP stdio bridge. Reads only the launching process key."""
import os
import asyncio
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool
from ai.memory.store import auth
from ai.tools.registry import TOOLS, call


async def main():
    key=os.environ["ZENTRIX_KEY"]
    user=auth(key)
    server=Server("zentrix",version="1.0.0")

    @server.list_tools()
    async def listing():
        return [Tool(name=name,description=t.fn.__doc__+f" Scope {t.permission}. Version {t.version}.",
                     inputSchema=t.inputs.model_json_schema(),outputSchema=t.outputs.model_json_schema())
                for name,t in TOOLS.items() if user[1]=="write" or t.permission=="read"]

    @server.call_tool(validate_input=False)
    async def dispatch(name,arguments):
        try:
            return {"result":await asyncio.to_thread(call,auth(key),name,arguments)}
        except Exception:
            raise ValueError("Tool request rejected or unavailable") from None

    async with stdio_server() as (reader,writer):
        await server.run(reader,writer,server.create_initialization_options())


if __name__=="__main__":
    asyncio.run(main())
