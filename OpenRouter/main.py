import requests
import json

response = requests.post(
  url="https://openrouter.ai/api/v1/chat/completions",
  headers={
    "Authorization": "Bearer YOUR_API_KEY",
    "Content-Type": "application/json",
  },
  data=json.dumps({
    "model": "stealth/ox-alpha",
    "messages": [
        {
          "role": "user",
          "content": "How many r's are in the word 'strawberry'?"
        }
      ],
    "reasoning": {"enabled": True}
  })
)

response = response.json()
response = response['choices'][0]['message']
print("Assistant's response:", response.get('content'))
messages = [
  {"role": "user", "content": "How many r's are in the word 'strawberry'?"},
  {
    "role": "assistant",
    "content": response.get('content'),
    "reasoning_details": response.get('reasoning_details')  # 
  },
  {"role": "user", "content": "Are you sure? Think carefully."}
]
response2 = requests.post(
  url="https://openrouter.ai/api/v1/chat/completions",
  data=json.dumps({
    "model": "stealth/ox-alpha",
    "messages": messages, 
    "reasoning": {"enabled": True}
  })
)



# print(response2)