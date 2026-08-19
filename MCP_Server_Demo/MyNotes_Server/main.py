from fastmcp import FastMCP
import json
from pathlib import Path
from datetime import date

NOTES_FILE = Path(__file__).parent/"notes.json"
mcp = FastMCP("MyNotes")

@mcp.tool
def check_working():
    """
    A simple tool to check if the FastMCP instance is working.
    """
    return "FastMCP is working!"

@mcp.tool
def add_note(note: str,category: str = "general") -> str:
    """
    A tool to add a note to the MyNotes instance.
    """
    if NOTES_FILE.exists():
        try:
            with open(NOTES_FILE, "r", encoding="utf-8") as f:
                notes = json.load(f)
        except json.JSONDecodeError:
            notes = []
    else:
        notes = []
    notes.append({
        "text": note,
        "date": date.today().isoformat(),
        "category": category
    })

    with open(NOTES_FILE, "w", encoding="utf-8") as f:
        json.dump(notes, f, indent=4, ensure_ascii=False)

    return f"Note added: {note}"




if __name__ == "__main__":
    mcp.run()