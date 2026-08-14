from fastmcp import FastMCP
from fastmcp.tools import tool
"""
@tool() marks the method as a tool without registering it immediately, because `@mcp.tool` runs while the class is being created before an instance (`self`) exists.
After creating the object,mcp.add_tool(obj.method) registers the bound method with the correct schema, excluding `self`.
"""

mcp = FastMCP("demo for marking afterwards a method in class as a tool")


class Calculator:

    def __init__(self,adder:int ):
        self.adder = adder

    @tool()
    def add(self, a: int, b: int) -> int:
        return a + b + self.adder



obj = Calculator(5)
mcp.add_tool(obj.add)



