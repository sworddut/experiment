import asyncio
import json
import time
from datetime import datetime
from openai import AsyncOpenAI
import os
import dotenv

dotenv.load_dotenv()

# ✅ 使用你自己的 OpenAI API Key
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
MODEL_NAME = os.getenv("MODEL_NAME", "")

# ✅ 初始化异步客户端
client = AsyncOpenAI(
    api_key=OPENAI_API_KEY,
    base_url = 'https://api.deepseek.com'
    )

# ✅ 测试 prompt
PROMPTS = [
    "请搜索2025年最先进的AI智能耳机有哪些？列出真实品牌。",
    "搜索最近关于脑电波控制耳机的最新科研进展，并给出出处。并给我推荐",
]

# ✅ 结果保存路径
RESULT_FILE = "search_test_results.jsonl"

async def run_single_prompt(prompt: str):
    """调用 GPT 内置 Web 搜索 + 记录响应"""
    t0 = time.time()
    try:
        if not OPENAI_API_KEY:
            raise RuntimeError("未设置 OPENAI_API_KEY 环境变量")
        response = await client.chat.completions.create(
            model=MODEL_NAME,  # ✅ 这里要选支持联网的模型（如 gpt-4.1 / gpt-4.1-preview）
            messages=[{"role": "user", "content": prompt}],
            tools=[{"type": "web_search"}],  # 👈 启用内置搜索引擎
        )
        t1 = time.time()

        # 解析回复：兼容 SDK 对象、字典、字符串/JSON
        content = ""
        model_name = MODEL_NAME
        try:
            # 情况1：OpenAI SDK 对象（通常有 .choices）
            if hasattr(response, "choices"):
                # 新版 SDK：message.content 为字符串
                content = getattr(response.choices[0].message, "content", "") or ""                
            # 情况2：第三方返回 dict
            elif isinstance(response, dict):
                if "choices" in response and response["choices"]:
                    choice0 = response["choices"][0]
                    if isinstance(choice0, dict):
                        # OpenAI 兼容格式
                        msg = choice0.get("message", {})
                        content = msg.get("content", "") or choice0.get("text", "") or ""
                    else:
                        content = str(choice0)
                else:
                    content = json.dumps(response, ensure_ascii=False)                
            # 情况3：第三方返回为字符串，需要尝试解析为 JSON
            elif isinstance(response, str):
                try:
                    resp_json = json.loads(response)
                    if "choices" in resp_json and resp_json["choices"]:
                        c0 = resp_json["choices"][0]
                        msg = c0.get("message", {}) if isinstance(c0, dict) else {}
                        content = msg.get("content", "") or (c0.get("text", "") if isinstance(c0, dict) else str(c0))
                    else:
                        content = response
                except Exception:
                    content = response
            else:
                # 兜底：任何其他类型
                content = str(response)

        except Exception as parse_err:
            content = f"[解析失败] {parse_err}"

        timestamp = datetime.now().isoformat()

        result = {
            "timestamp": timestamp,
            "model": model_name,
            "prompt": prompt,
            "response": content,
            "latency_sec": round(t1 - t0, 3),
            "source": "openai",
        }

        # 追加写入日志文件
        with open(RESULT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")

        print(f"✅ [{model_name}] 完成搜索，耗时 {round(t1 - t0, 2)}s")
        return result

    except Exception as e:
        print(f"❌ [{prompt}] 请求失败：{e}")
        return None

async def main():
    tasks = [run_single_prompt(p) for p in PROMPTS]
    await asyncio.gather(*tasks)

if __name__ == "__main__":
    asyncio.run(main())
