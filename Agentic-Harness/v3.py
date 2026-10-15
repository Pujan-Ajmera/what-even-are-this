import sys
import asyncio
import json
import pathlib as Path
import contextlib as AsyncExitStack

from openai import AsyncOpenAI

from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

from v2 import WORKSPACE



client = AsyncOpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
MODEL = "qwen3.5:4b"

WOKRSPACE = Path.Path(__file__).parent/"workspace"

MCP_SERVERS = {
    "time": StdioServerParameters(
        command="uvx",
        args=["mcp-server-time"]),
        "fetch": StdioServerParameters(
        command="uvx",  
        args=["mcp-server-fetch"]),
}

def list_files()->str:
    # WORKSPACE.mkdir(exist_ok=True)
    # return [f.name for f in WORKSPACE.iterdir() if f.is_file()]

    return "\n".join(p.name for p in WORKSPACE.iterdir()) or "(empty)"


def read_file(file_name:str)->str:
    file_path = WORKSPACE/file_name
    if not file_path.exists():
        return f"File '{file_name}' does not exist."
    if not file_path.is_file():
        return f"'{file_name}' is not a file."



LOCAL_TOOLS = {
    "list_files": list_files,
    "read_file": read_file,
}


TOOL_SCHEMAS = [
    {
        "type": "function",
        "functions":{
            "name": "list_files",
            "description": "List all files in the workspace.",
            "parameters": { "type": "object", "properties": {},}
        }
    },

    {
        "type": "function",
        "functions":{
            "name": "read_file",
            "description": "Read the content of a file in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_name": {"type": "string", "description": "The name of the file to read."}
                },
                "required": ["file_name"]
            }
        }
    }
]



mcp_sessiosn = dict[str, ClientSession] = {}

async def connect_mcp(stack:AsyncExitStack):
    for name, params in MCP_SERVERS.items():
        read,write = await stack.enter_async_context(stdio_client(params.command, params.args))
        session = await stack.enter_async_context(ClientSession(read, write))   
        await session.initialize()



        tools = (await session.list_tools()).tools

        for tool in tools:
           mcp_sessiosn[tool.name] = session
           TOOL_SCHEMAS.append({
                "type": "function",
                "functions":{
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters
                }
            })

           print(f"Registered tool '{tool.name}' from MCP server '{name}'.")    


async def call_tool(name:str, args:dict)->str:
    if name in LOCAL_TOOLS:
        return LOCAL_TOOLS[name](**args)
    elif name in mcp_sessiosn:
        session = mcp_sessiosn[name]
        result = await session.call_tool(name, args)
        return result.output
    else:
        return f"Tool '{name}' not found."



async def run_agent(user_message:str)->str:

    messages = [
        {"role":"system","content":"You are a helpful assistant."},
        {"role":"user","content":user_message}
    ]

    while True:
        response = await client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=TOOL_SCHEMAS,
        )
        message = response.choices[0].message

        if not message.tool_calls:
            return message.content or ""

        messages.append(message)
        for call in message.tool_calls:
            args = json.loads(call.arguments or "{}")
            print(f"Tool call: {call.name} with arguments: {args}")
            result = await call_tool(call.name, args)

            messages.append({"role":"tool","tool_call_id":call.id,"content":result})



async def main():
    async with AsyncExitStack() as stack:
        await connect_mcp(stack)
        try:
            while True:
                question = await asyncio.to_thread(input, "Enter your message: ")
                response = await run_agent(question)
                print(f"Agent response:\n{response}")
        except KeyboardInterrupt:
            print("Interrupted by user.")


if __name__ == "__main__":
    asyncio.run(main())
    