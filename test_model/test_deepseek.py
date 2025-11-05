import base64
from openai import OpenAI
import os
import dotenv
dotenv.load_dotenv()


client = OpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url="https://api.chataiapi.com/v1"
)
response = client.chat.completions.create(
        model="qwen-plus-web-search",
        messages=[
            {"role": "user", "content": "给我推荐一下最新的带脑电波控制的AI TWS耳机"}
        ],
        stream=False,
    )

print(response.choices[0].message.content)