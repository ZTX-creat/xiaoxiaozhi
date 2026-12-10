"""端到端冒烟：登录 → 建会话 → 问活动 → 选场次 → 走路线。

用法：
    python scripts/smoke_chat.py [base_url]
默认 http://127.0.0.1:8080
"""

from __future__ import annotations

import sys

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080"


def main() -> None:
    client = httpx.Client(base_url=BASE, timeout=120)

    health = client.get("/api/health").json()
    print("health:", health)

    login = client.post("/api/auth/login", json={"username": "admin", "password": "admin123456"})
    if login.status_code != 200:
        print("登录失败：", login.status_code, login.text[:200])
        return
    token = login.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    print("登录成功：", login.json()["user"]["display_name"], login.json()["user"]["role"])

    activities = client.get("/api/activities", headers=headers, params={"organizer": "工会"}).json()
    print(f"今天的工会活动：{len(activities)} 场")
    for item in activities:
        print("  -", item["start_at"][11:16], item["title"], "@", item["location_name"])

    session = client.post("/api/chat/sessions", headers=headers).json()
    sid = session["id"]
    print("会话 id:", sid)

    question = "今天学校工会有啥活动吗？有的话我从A3多久能到活动现场？"
    print("\n用户：", question)
    turn = client.post(f"/api/chat/sessions/{sid}/turns", headers=headers, json={"message": question})
    print("状态码:", turn.status_code)
    data = turn.json()
    print("意图：", data["answer"])
    print("工具步骤：")
    for step in data["steps"]:
        print(f"  [{step['label']}] {step['arguments']} -> ok={step['ok']} {step['latency_ms']}ms")
    print("选项：", [f"{c['index']}.{c['title']}" for c in data["choices"]])

    if data["choices"]:
        choice = "第二场"
        print("\n用户：", choice)
        turn = client.post(f"/api/chat/sessions/{sid}/turns", headers=headers, json={"message": choice})
        data = turn.json()
        print("状态码:", turn.status_code)
        print("回答：", data["answer"])
        print("工具步骤：")
        for step in data["steps"]:
            print(f"  [{step['label']}] {step['arguments']} -> ok={step['ok']}")
            if step["name"] == "walk_route":
                print("     结果:", step["result"].get("summary"))
        print("模型:", data["model"], "耗时:", data["elapsed_ms"], "ms", "兜底:", data["fallback"])


if __name__ == "__main__":
    main()
