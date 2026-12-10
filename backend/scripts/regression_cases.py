"""几种常见问法的回归检查（需要后端已启动 + 已配置大模型）。"""

from __future__ import annotations

import httpx

BASE = "http://127.0.0.1:8080"
CASES = [
    "从 A3 到图书馆怎么走？",
    "今天有什么活动？",
    "明天有什么讲座？",
    "从 A3 到火星基地怎么走？",
]


def main() -> None:
    client = httpx.Client(base_url=BASE, timeout=180)
    token = client.post("/api/auth/login", json={"username": "admin", "password": "admin123456"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    for question in CASES:
        session = client.post("/api/chat/sessions", headers=headers).json()
        data = client.post(
            f"/api/chat/sessions/{session['id']}/turns", headers=headers, json={"message": question}
        ).json()
        tools = [f"{step['name']}({'ok' if step['ok'] else 'fail'})" for step in data["steps"]]
        print(f"\n问：{question}")
        print(f"  工具：{tools or '无'}｜选项：{len(data['choices'])} 个｜兜底：{data['fallback']}")
        print("  答：" + data["answer"].replace("\n", " ")[:160])


if __name__ == "__main__":
    main()
