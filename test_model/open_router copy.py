from openai import OpenAI
import os
import dotenv
dotenv.load_dotenv()
client = OpenAI(
  base_url="https://openrouter.ai/api/v1",
  api_key=os.getenv("OPENROUTER_API_KEY"),
)

completion = client.chat.completions.create(
  extra_headers={
    "HTTP-Referer": "https://openrouter.ai/", # Optional. Site URL for rankings on openrouter.ai.
    "X-Title": "OpenRouter", # Optional. Site title for rankings on openrouter.ai.
  },
#   model="meta-llama/llama-3.3-8b-instruct:free:online",
  model="qwen/qwen3-32b:online",
  messages=[
    {
      "role": "user",
      "content": "帮我搜索一下2025年诺贝尔奖获得者有哪些？"
    }
  ] 
)   

print(completion.choices[0].message.content)
