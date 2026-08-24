# ui using mcp

# fastmcp dev apps .\3.py  if you are running apps locally use this so that we can run the app in the browser and see the UI without client


from prefab_ui.app import PrefabApp
from prefab_ui.components import Column, Heading, Text, Badge, Row
from fastmcp import FastMCP

mcp = FastMCP("Ui MCP")


@mcp.tool(app=True)
def ui_tool(name:str) -> PrefabApp:
    """Greet someone with a visual card."""
    with Column(gap=4, css_class="p-6") as view:
        Heading(f"Hello, {name}!")
        with Row(gap=2, align="center"):
            Text("Status")
            Badge("Greeted", variant="success")

    return PrefabApp(view=view)