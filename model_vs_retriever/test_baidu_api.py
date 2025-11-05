import asyncio
from appbuilder.mcp_server.client import MCPClient
import dotenv
import os
dotenv.load_dotenv()
async def main():
    client = MCPClient()
    await client.connect_to_server(service_url=service_url)
    print(client.tools)
    result = await client.call_tool("AIsearch", {"query": "最新 ai tws耳机 脑电波控制"})
    print(result)
if __name__ == "__main__":
    service_url = (
        "http://appbuilder.baidu.com/v2/ai_search/mcp/sse?api_key=" + os.getenv("BAIDU_MCP_API_KEY", "")
    )
    loop = asyncio.get_event_loop()
    loop.run_until_complete(main())