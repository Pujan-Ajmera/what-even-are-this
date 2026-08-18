import asyncio
from fastmcp import Client


client = Client("http://localhost:8000/mcp")





async def call_function_fun():
    async with client:
        result = await client.call_tool("fun",{"a":1,"b":2})
        # print(f"fun  (without annotations): {result}")
        print(f"Type: {type(result.structured_content)}")

async def call_function_fun_with_annotations():
    async with client:
        result2 = await client.call_tool("fun2",{"a":1,"b":2})
        # print(f"fun2 (with annotations):    {result2}")   
        print(f"Type: {type(result2.structured_content['result'])}")


asyncio.run(call_function_fun())
asyncio.run(call_function_fun_with_annotations())

