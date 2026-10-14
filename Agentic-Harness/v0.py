import sys
# print(sys.__version__)
sys.stdout.reconfigure(encoding='utf-8')


from openai import OpenAI

client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
MODEL = "qwen3.5:4b"



def chat(user_message:str)->str:
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": user_message},
        ],
    )

    return response.choices[0].message.content or ""



if __name__ == "__main__":
    print(f"v0 assistance ({MODEL}) - ctrl+c to exit")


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
