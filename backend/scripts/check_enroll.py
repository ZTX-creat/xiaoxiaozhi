"""验证“报名 + 提醒 + 路线”组合（使用全新学生账号，避免重复报名干扰）。"""

from __future__ import annotations

import time

import httpx

BASE = "http://127.0.0.1:8080"


def main() -> None:
    client = httpx.Client(base_url=BASE, timeout=300)
    username = f"stu{int(time.time()) % 100000}"

    registered = client.post(
        "/api/auth/register",
        json={"username": username, "password": "123456", "display_name": "测试同学"},
    )
    if registered.status_code != 200:
        print("注册失败:", registered.status_code, registered.text[:200])
        return
    token = registered.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    print("学生账号:", username)

    session = client.post("/api/chat/sessions", headers=headers).json()
    sid = session["id"]

    def say(text: str) -> dict:
        data = client.post(
            f"/api/chat/sessions/{sid}/turns", headers=headers, json={"message": text}
        ).json()
        print(f"\n我：{text}")
        print(f"  工具：{[s['name'] for s in data['steps']]}")
        print(f"  小智：{data['answer'].replace(chr(10), ' ')[:260]}")
        return data

    say("明天有什么讲座？")
    say("帮我报这场，提前20分钟提醒我，我从A3过去")

    print("\n报名:", [(e["title"], e["status"]) for e in client.get("/api/enrollments", headers=headers).json()])
    print("行程:", [(i["title"], i["depart_at"], i["remind_at"]) for i in client.get("/api/intents", headers=headers).json()])


if __name__ == "__main__":
    main()
