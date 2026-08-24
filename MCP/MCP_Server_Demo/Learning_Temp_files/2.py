from fastmcp import FastMCP


mcp = FastMCP("demo 2")


@mcp.tool
def greet(name:str)->str:
    return f"Hello {name}!"



if __name__ == "__main__":
    mcp.run(transport="http", host="localhost", port=8000,path="/one")