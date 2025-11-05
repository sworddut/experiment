import os
import time
import datetime
import json
import asyncio
import aiohttp  # 用于并发请求
from openai import AsyncOpenAI  # OpenAI 官方 SDK
from typing import List, Dict, Any, Optional
from appbuilder.mcp_server.client import MCPClient
import dotenv

dotenv.load_dotenv()


# OpenAI API Key（推荐用环境变量，不要硬编码）
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
if not OPENROUTER_API_KEY:
    raise RuntimeError("请设置环境变量 OPENROUTER_API_KEY")

OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
GOOGLE_CSE_ID = os.getenv("GOOGLE_CSE_ID", "")
USE_GOOGLE_SEARCH = os.getenv("USE_GOOGLE_SEARCH", "1") == "1"
BAIDU_MCP_SERVICE_URL = os.getenv("BAIDU_MCP_SERVICE_URL", "")
BAIDU_MCP_MODEL = os.getenv("BAIDU_MCP_MODEL", "ERNIE-3.5-8K")
BAIDU_MCP_HTTP_BASE = os.getenv("BAIDU_MCP_HTTP_BASE", "")  # e.g. https://qianfan.baidubce.com/v2/ai_search/mcp
BAIDU_MCP_BEARER = os.getenv("BAIDU_MCP_BEARER", "")      # e.g. Bearer bce-v3/...

oai_client = AsyncOpenAI(base_url=OPENROUTER_BASE_URL, api_key=OPENROUTER_API_KEY)

# 如果你还有别的 LLM 接口（例如你们自己的 deepseek 接口、其他公司 API），可以在下面增加配置
INTERFACES = {
    "gpt4o_mini": {
        "type": "openrouter",
        "model": "openai/gpt-4o-mini",
    },
    "claude_3_7_sonnet": {
        "type": "openrouter",
        "model": "anthropic/claude-3.7-sonnet",
    },
    # 可以继续添加别的接口（OpenRouter 模型 ID）
}

# 输出文件路径
OUTPUT_PATH = os.getenv("OUTPUT_PATH", "search_test_results.jsonl")

# 是否打印调试信息
DEBUG = True

# ---- 工具函数 ----

def current_utc_timestamp() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def make_metadata_entry(prompt: str, interface_name: str, model: str, source_tag: str = "") -> Dict[str, Any]:
    return {
        "timestamp": current_utc_timestamp(),
        "interface": interface_name,
        "model": model,
        "prompt": prompt,
        "source_tag": source_tag,
    }

async def _google_search_context(prompt: str) -> str:
    if not USE_GOOGLE_SEARCH or not GOOGLE_API_KEY or not GOOGLE_CSE_ID:
        return ""
    params = {
        "key": GOOGLE_API_KEY,
        "cx": GOOGLE_CSE_ID,
        "q": prompt,
        "num": 5,
        "gl": "us",
        "hl": "zh-CN",
    }
    async with aiohttp.ClientSession() as session:
        async with session.get("https://www.googleapis.com/customsearch/v1", params=params, timeout=20) as resp:
            try:
                data = await resp.json()
            except Exception:
                text = await resp.text()
                return text[:2000]
    items = data.get("items", []) if isinstance(data, dict) else []
    parts = []
    for it in items:
        title = it.get("title", "")
        snippet = it.get("snippet", "")
        link = it.get("link", "")
        parts.append(f"Title: {title}\nSnippet: {snippet}\nURL: {link}")
    return "\n\n".join(parts)[:6000]

async def _baidu_search_context(prompt: str) -> str:
    # 1) Prefer HTTP tools API (no long-lived SSE)
    if BAIDU_MCP_HTTP_BASE and BAIDU_MCP_BEARER:
        try:
            headers = {"Authorization": BAIDU_MCP_BEARER}
            body = {"name": "AIsearch", "arguments": {"query": prompt, "model": BAIDU_MCP_MODEL}}
            async with aiohttp.ClientSession(headers=headers) as session:
                async with session.post(f"{BAIDU_MCP_HTTP_BASE}/tools/call", json=body, timeout=30) as resp:
                    txt = await resp.text()
                    try:
                        data = await resp.json()
                    except Exception:
                        data = {"raw": txt}
            return json.dumps(data, ensure_ascii=False)[:6000]
        except Exception:
            pass

    # 2) Fallback to SSE client
    if BAIDU_MCP_SERVICE_URL:
        try:
            client = MCPClient()
            service_url = BAIDU_MCP_SERVICE_URL
            # 若为 SSE 端点但未携带 api_key，则自动拼接
            if "api_key=" not in service_url:
                api_key = os.getenv("BAIDU_MCP_API_KEY", "")
                if api_key:
                    sep = "&" if "?" in service_url else "?"
                    service_url = f"{service_url}{sep}api_key={api_key}"
            await client.connect_to_server(service_url=service_url)
            result = await client.call_tool("AIsearch", {"query": prompt, "model": BAIDU_MCP_MODEL})
            if isinstance(result, dict):
                return json.dumps(result, ensure_ascii=False)[:6000]
            return str(result)[:6000]
        except Exception as e:
            pass
    params = {"wd": prompt, "ie": "utf-8", "rn": "5"}
    async with aiohttp.ClientSession(headers={"User-Agent": "Mozilla/5.0"}) as session:
        async with session.get("https://www.baidu.com/s", params=params, timeout=20) as resp:
            text = await resp.text()
    try:
        import re
        items = []
        for m in re.finditer(r'<h3[^>]*>.*?<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?</h3>.*?<div[^>]*class=".*?c-abstract.*?"[^>]*>(.*?)</div>', text, re.S|re.I):
            link = m.group(1)
            title = re.sub('<[^<]+?>', '', m.group(2))
            snippet = re.sub('<[^<]+?>', '', m.group(3))
            items.append((title.strip(), snippet.strip(), link))
            if len(items) >= 5:
                break
        parts = [f"Title: {t}\nSnippet: {s}\nURL: {u}" for t,s,u in items]
        return "\n\n".join(parts)[:6000]
    except Exception:
        return text[:2000]

async def call_openai_chat(interface_cfg: dict, prompt: str, metadata: dict, retriever: str = "baseline") -> Dict[str, Any]:
    """
    使用 OpenAI SDK（或 HTTP REST）发一个 ChatCompletion 请求，返回响应 + header + metadata。
    """
    model = interface_cfg.get("model")
    context = ""
    if retriever == "google":
        context = await _google_search_context(prompt)
    elif retriever == "baidu":
        context = await _baidu_search_context(prompt)
    elif retriever == "openrouter_online":
        model = model + ":online"
    msgs = []
    if context:
        msgs.append({"role": "system", "content": f"You have access to recent web context from Google. Use it to answer and cite URLs.\n\n{context}"})
    msgs.append({"role": "user", "content": prompt})

    try:
        resp = await oai_client.chat.completions.create(
            model=model,
            messages=msgs,
            stream=False,
        )
        content = resp.choices[0].message.get("content") if hasattr(resp.choices[0].message, "get") else resp.choices[0].message.content
        return {
            "metadata": metadata,
            "response": {"choices": [{"message": {"content": content}}], "model": model},
            "http_status": 200,
            "http_headers": {},
            "raw_text": content,
        }
    except Exception as e:
        return {
            "metadata": metadata,
            "response": {"error": str(e)},
            "http_status": 500,
            "http_headers": {},
            "raw_text": str(e),
        }

async def call_rest_interface(interface_cfg: dict, prompt: str, metadata: dict) -> Dict[str, Any]:
    """
    通用 REST 接口调用模板（假设该接口接受 JSON body 包含 {model, prompt, ...}）
    """
    url = interface_cfg["endpoint"]
    api_key = interface_cfg.get("api_key")
    headers = {
        "Content-Type": "application/json",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    body = {
        "model": interface_cfg.get("model"),
        "prompt": prompt,
        # 你可以在这里把 metadata 嵌入 body 下发（如果对方接口支持的话）
        # "metadata": metadata
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(url, headers=headers, json=body) as resp:
            resp_text = await resp.text()
            try:
                resp_json = await resp.json()
            except:
                resp_json = {"error": "非 JSON 响应", "text": resp_text}
            resp_headers = dict(resp.headers)
            return {
                "metadata": metadata,
                "response": resp_json,
                "http_status": resp.status,
                "http_headers": resp_headers,
                "raw_text": resp_text,
            }

async def call_interface(interface_name: str, prompt: str, source_tag: str = "", retriever: str = "baseline") -> Dict[str, Any]:
    """
    对某一个接口（如 openai / deepseek）发请求
    """
    interface_cfg = INTERFACES[interface_name]
    model = interface_cfg.get("model", "")
    metadata = make_metadata_entry(prompt, interface_name, model, source_tag)

    if interface_cfg["type"] == "openrouter":
        return await call_openai_chat(interface_cfg, prompt, metadata, retriever=retriever)
    elif interface_cfg["type"] == "rest":
        return await call_rest_interface(interface_cfg, prompt, metadata)
    else:
        raise ValueError(f"未知接口类型：{interface_cfg['type']}")

async def batch_send(prompts: List[str], interfaces: List[str], source_tag: str = "") -> List[Dict[str, Any]]:
    """
    批量对多个接口 + 多个 prompt 发请求，返回所有响应的列表。
    """
    tasks = []
    for interface_name in interfaces:
        for p in prompts:
            tasks.append(call_interface(interface_name, p, source_tag))
    results = await asyncio.gather(*tasks, return_exceptions=True)
    # 如果某些任务出错（异常被 catch 为 Exception），你可以在这里处理
    final = []
    for r in results:
        if isinstance(r, Exception):
            final.append({"error": str(r)})
        else:
            final.append(r)
    return final

def _truncate(s: str, n: int = 220) -> str:
    if s is None:
        return ""
    return s if len(s) <= n else s[:n] + "…"

async def compare_single_prompt(prompt: str) -> str:
    interfaces = list(INTERFACES.keys())
    retrievers = ["baseline", "google", "baidu", "openrouter_online"]
    rows = []
    records = []
    for iface in interfaces:
        row = {"model": INTERFACES[iface]["model"], "cells": []}
        for r in retrievers:
            res = await call_interface(iface, prompt, source_tag=f"cmp:{r}", retriever=r)
            text = res.get("raw_text") or json.dumps(res.get("response"), ensure_ascii=False)
            records.append({
                "timestamp": current_utc_timestamp(),
                "model": row["model"],
                "retriever": r,
                "prompt": prompt,
                "text": text,
            })
            row["cells"].append(_truncate(text))
        rows.append(row)
    md = ["| model | baseline | google | baidu | online |", "| - | - | - | - | - |"]
    for r in rows:
        md.append("| " + r["model"] + " | " + " | ".join(r["cells"]) + " |")
    if records:
        save_results_to_file(records, OUTPUT_PATH)
        print(f"saved {len(records)} records to {OUTPUT_PATH}")
    return "\n".join(md)

def save_results_to_file(results: List[Dict[str, Any]], path: str):
    """
    将结果按 JSON Lines 的格式追加写到文件中
    """
    dirpath = os.path.dirname(path)
    if dirpath:
        os.makedirs(dirpath, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        for rec in results:
            # rec 是 dict，确保可序列化
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

# ---- 主流程入口 ----

def run_batch(prompts: List[str], source_tag: str = ""):
    interfaces = list(INTERFACES.keys())
    if DEBUG:
        print(f"要发送到的接口：{interfaces}")
        print(f"prompts: {prompts}")

    loop = asyncio.get_event_loop()
    results = loop.run_until_complete(batch_send(prompts, interfaces, source_tag))
    # 保存结果
    save_results_to_file(results, OUTPUT_PATH)
    if DEBUG:
        print(f"已保存 {len(results)} 条结果到 {OUTPUT_PATH}")


if __name__ == "__main__":
    single_prompt = os.getenv("CMP_PROMPT", "给我推荐一下最新的带脑电波控制的AI TWS耳机，并附上可点击来源链接")
    table = asyncio.run(compare_single_prompt(single_prompt))
    print(table)
