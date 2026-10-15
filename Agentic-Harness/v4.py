import sys
import json
import pathlib as Path
from openai import OpenAI

sys.stdout.reconfigure(encoding='utf-8')
client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
MODEL = "qwen3.5:4b"


WORKSPACE = Path.Path(__file__).parent/"workspace"
MEMORY_FILE = Path.Path(__file__).parent/"memory.md"



def load_memory()->str:
    if not MEMORY_FILE.exists():
        return "(memory is empty)"
    if not MEMORY_FILE.is_file():
        return f"'{MEMORY_FILE.name}' is not a file."
    
    return MEMORY_FILE.read_text(encoding='utf-8')


def save_memory(content:str)->str:
    MEMORY_FILE.write_text(content, encoding='utf-8')
    return f"Memory saved to '{MEMORY_FILE.name}'."

def list_files()->str:
    # WORKSPACE.mkdir(exist_ok=True)
    # return [f.name for f in WORKSPACE.iterdir() if f.is_file()]

    return "\n".join(p.name for p in WORKSPACE.iterdir()) or "(empty)"


def read_file(file_name:str)->str:
    file_path = WORKSPACE/file_name
    if not file_path.exists():
        return f"File '{file_name}' does not exist."
    if not file_path.is_file():
        return f"'{file_name}' is not a file."


TOOLS = {
    "list_files": list_files,
    "read_file": read_file,
    "load_memory": load_memory,
    "save_memory": save_memory,
}   

TOOL_SCHEMAS = [
    {
        "  type": "function",
        "functions":{   
        "name": "list_files",
            "description": "List all files in the workspace.",
            "parameters": { "type": "object", "properties": {},}
        }
    },
    {   
    "type": "function",
        "functions":{
            "name": "read_file",
            "description": "Read the content of a file in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_name": {"type": "string", "description": "The name of the file to read."}
                },
                "required": ["file_name"]
            }
        }
    },
    {
        "type": "function",
        "functions":{
            "name": "load_memory",
            "description": "Load the content of the memory file.",
            "parameters": { "type": "object", "properties": {},}
        }
    },
    {
        "type": "function",
        "functions":{
            "name": "save_memory",
            "description": "Save content to the memory file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "The content to save to memory."}
                },
                "required": ["content"]
            }
        }
    },
]

SYSTEM_PROMPT = """You are a helpful assistant. 

here is what you remember from previous conversations:
{memory}


when you learn new lasting facts, you should save them to memory using the 'save_memory' tool.

"""

def run_agent(user_message:str)->str:
    memory = load_memory()
    system_prompt = SYSTEM_PROMPT.format(memory=memory)

    messages = [
        {"role":"system","content":system_prompt},
        {"role":"user","content":user_message}
    ]

    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=TOOL_SCHEMAS,
    )
    message = response.choices[0].message

    if not message.tool_calls:
        return message.content or ""


if __name__ == "__main__":
    user_message = input("Enter your message: ")
    response = run_agent(user_message)
    print(f"Agent response: {response}")