import asyncio
from fastmcp import Client

client = Client("http://localhost:8000/one")

# chatgpt says that this mcp in the link is the name of the server which we made like mcp = FastMCP("demo 2")
# but this is wrong we can set the path from mcp to otehr thing even when keeping the mcp = FastMCP()


async def call_tool(name:str):
    async with client as c:
        result = await c.call_tool("greet", {"name":name})
        print(result.structured_content['result'])


asyncio.run(call_tool("Lloyd"))

