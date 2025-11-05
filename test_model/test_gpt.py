import base64
from openai import OpenAI
import os
import dotenv
dotenv.load_dotenv()


client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url="https://api.chataiapi.com/v1"
)
response = client.responses.create(
    model="gpt-4o-search-preview",
    input="给我推荐一下最新的带脑电波控制的AI TWS耳机"
)


print(response.output_text)