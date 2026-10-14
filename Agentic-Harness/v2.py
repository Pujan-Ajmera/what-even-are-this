import sys
import json
import pathlib as Path

from openai import OpenAI

sys.stdout.reconfigure(encoding='utf-8')


client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
MODEL = "qwen3.5:4b"

WORKSPACE = Path.Path(__file__).parent/"workspace"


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
    
    return file_path.read_text(encoding='utf-8')


def write_file(file_name:str, content:str)->str:
    file_path = WORKSPACE/file_name
    file_path.write_text(content, encoding='utf-8')
    return f"File '{file_name}' written successfully."


TOOLS = {
    "list_files": list_files,
    "read_file": read_file,
    "write_file": write_file,
}


TOOL_SCHEMAS = [
    {
        "type": "function",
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
            "name": "write_file",
            "description": "Write content to a file in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_name": {"type": "string", "description": "The name of the file to write."},
                    "content": {"type": "string", "description": "The content to write to the file."}
                },
                "required": ["file_name", "content"]
            }
        }
    }
]

# additionally add a agentic loop in iter
def chat(user_message:str)->str:

    messages = [
        {"role":"system","content":"You are a helpful assistant."},
        {"role":"user","content":user_message}
    ]


    while True:
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=TOOL_SCHEMAS,
        )
        message = response.choices[0].message

        if not message.tool_calls:
            return message.content or ""

        messages.append(message)
        for call in message.tool_calls:
            args = json.loads(call.arguments or "{}")
            print(f"Tool call: {call.name} with arguments: {args}")
            result = TOOLS[call.name](**args)

            messages.append({"role":"tool","tool_call_id":call.id,"content":result})


        # final= client.chat.completions.create(
        #     model=MODEL,
        #     messages=messages,
        # )

        # return final.choices[0].message.content or ""



if __name__ == "__main__":
    print(f"v1 assistance ({MODEL}) - ctrl+c to exit")


    try:
        while True:
            user_input = input("User: ")
            if user_input.strip().lower() in ["exit", "quit"]:
                print("Exiting...")
                break

            response = chat(user_input)
            print(f"Assistant: {response}")
    except KeyboardInterrupt:
        print("\nExiting...")
