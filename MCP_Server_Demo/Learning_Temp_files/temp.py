from fastmcp import FastMCP

from fastmcp.dependencies import Depends


mcp = FastMCP("demo for depending parameter")


def get_id() -> str:
    return "yeah"


@mcp.tool()
def greet(name: str, id: str = Depends(get_id)) -> str:
    return f"Hello {name}, your id is {id}" 


