from fastmcp import FastMCP

from fastmcp.dependencies import Depends


mcp = FastMCP("demo for depending parameter")


def get_id() -> int:
    return 42


@mcp.tool()
def greet(name: str, id: int = Depends(get_id)) -> str:
    return f"Hello {name}, your id is {id}" 


