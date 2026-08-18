from fastmcp import FastMCP

mcp = FastMCP("MyNotes")


@mcp.tool

def check_working():
    """
    A simple tool to check if the FastMCP instance is working.
    """
    return "FastMCP is working!"

if __name__ == "__main__":
    mcp.run()