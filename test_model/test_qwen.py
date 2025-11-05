from openai import OpenAI
import os
import dotenv
dotenv.load_dotenv()

# 从环境变量中获取您的API KEY，配置方法见：https://www.volcengine.com/docs/82379/1399008
api_key = os.getenv('QWEN_API_KEY')

client = OpenAI(
    base_url='https://dashscope.aliyuncs.com/compatible-mode/v1',
    api_key=api_key
)

tools = [{
    "type": "web_search",
}]

# 创建一个对话请求
completion = client.chat.completions.create(
    model="qwen-plus",  # 模型列表：https://help.aliyun.com/zh/model-studio/getting-started/models
    messages=[
        {'role': 'system', 'content': 'You are a helpful assistant.'},
        {'role': 'user', 'content': '你是谁？'}
        ],
    tools=tools
)
print(completion)