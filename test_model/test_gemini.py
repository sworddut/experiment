from google import genai
from google.genai import types
import dotenv
import os
dotenv.load_dotenv()

client = genai.Client(api_key=os.getenv("GENIMI_API_KEY"))

grounding_tool = types.Tool(
    google_search=types.GoogleSearch()
)

config = types.GenerateContentConfig(
    tools=[grounding_tool]
)

response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents="给我推荐一下最新的带脑电波控制的AI TWS耳机",
    config=config,
)

print(response.text)