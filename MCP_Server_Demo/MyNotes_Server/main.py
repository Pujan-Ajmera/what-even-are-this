#region imports
from fastmcp import FastMCP
import json
from pathlib import Path
from datetime import datetime
#endregion

#region constants
NOTES_FILE = Path(__file__).parent/"notes.json"
mcp = FastMCP("MyNotes")
CATEGORIES = {
    "college": ["college", "collage", "university", "studies", "study"],
    "work": ["work", "job", "office", "internship"],
    "personal": ["personal", "life"],
    "ideas": ["idea", "ideas", "thought"],
    "learning": ["learning", "learn", "tutorial", "course"],
    "projects": ["project", "projects"],
    "other": ["other", "misc", "miscellaneous"]
}
#endregion

#region functions
def normalize_category(category: str) -> str:
    category = category.lower().strip()

    for standard_category, aliases in CATEGORIES.items():
        if category in aliases:
            return standard_category

    return "other"
#endregion

#region tools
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
    category = normalize_category(category)

    if NOTES_FILE.exists():
        try:
            with open(NOTES_FILE, "r", encoding="utf-8") as f:
                notes = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            notes = []
    else:
        notes = []
    notes.append({
        "text": note,
        "category": category,
        "date": datetime.now().strftime("%Y-%m-%d"),
    })

    with open(NOTES_FILE, "w", encoding="utf-8") as f:
        json.dump(notes, f, indent=4, ensure_ascii=False)

    return f"Note added: {note}"
#endregion

@mcp.tool

def get_notes(category: str = None) -> list:
    """
    A tool to retrieve notes from the MyNotes instance.
    """
    if NOTES_FILE.exists():
        try:
            with open(NOTES_FILE,"r", encoding="utf-8") as f:
                notes = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            notes = []
    else:
        notes = []

    if category is not None:
        category = normalize_category(category)
        notes = [note for note in notes if note["category"] == category]

    return notes


if __name__ == "__main__":
    mcp.run()
