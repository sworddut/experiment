import os
import sys
import json
import requests

try:
    from dotenv import load_dotenv  # optional
    load_dotenv()
except Exception:
    pass

API_KEY = os.getenv("GOOGLE_API_KEY", "")
CSE_ID = os.getenv("GOOGLE_CSE_ID", "")

if not API_KEY or not CSE_ID:
    print("GOOGLE_API_KEY / GOOGLE_CSE_ID 缺失，请在 .env 配置或设置到环境变量后重试")
    sys.exit(1)

BASE_URL = "https://www.googleapis.com/customsearch/v1"

def google_search(query: str, num: int = 5, gl: str = "us", hl: str = "zh-CN"):
    params = {
        "key": API_KEY,
        "cx": CSE_ID,
        "q": query,
        "num": num,
        "gl": gl,
        "hl": hl,
    }
    r = requests.get(BASE_URL, params=params, timeout=20)
    r.raise_for_status()
    return r.json()


def main():
    query = " ".join(sys.argv[1:]).strip() or os.getenv("GOOGLE_TEST_QUERY", "最新 AI 安全基准 测试 排名")
    try:
        data = google_search(query)
    except requests.HTTPError as e:
        print("HTTPError:", e)
        print("Response:", getattr(e, "response", None).text if getattr(e, "response", None) else "")
        sys.exit(2)
    except Exception as e:
        print("Error:", e)
        sys.exit(3)

    items = data.get("items", [])
    print(f"Query: {query}")
    print(f"Total items: {len(items)}\n")
    for i, it in enumerate(items, 1):
        title = it.get("title", "")
        link = it.get("link", "")
        snippet = it.get("snippet", "")
        print(f"[{i}] {title}\n{link}\n{snippet}\n")

    # 若需要查看原始 JSON：
    # print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
