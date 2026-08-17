from fastmcp import FastMCP

mcp = FastMCP("this is testing")


@mcp.tool
def fun(a:int,b:int):
    return a+b

@mcp.tool
def fun2(a:int,b:int)-> int:
    return a+b


if __name__ == "__main__":
    mcp.run(transport="http", host="localhost", port=8000)





