"""检查采集接口：列数据源、抓一次、看待审草稿。"""

from __future__ import annotations

import json

import httpx

BASE = "http://127.0.0.1:8080"


def main() -> None:
    client = httpx.Client(base_url=BASE, timeout=300)
    token = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123456"}
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    print("health:", client.get("/api/health").json())

    sources = client.get("/api/admin/sources", headers=headers).json()
    print("数据源:", json.dumps(sources, ensure_ascii=False, indent=1))
    if not sources:
        print("没有数据源")
        return

    run = client.post(f"/api/admin/sources/{sources[0]['id']}/fetch", headers=headers)
    print("抓取状态:", run.status_code)
    print("抓取结果:", json.dumps(run.json(), ensure_ascii=False))

    items = client.get(
        "/api/admin/crawl-items", headers=headers, params={"status": "all", "limit": 30}
    ).json()
    print(f"\n共 {len(items)} 条草稿：")
    for item in items:
        extracted = item.get("extracted") or {}
        print(
            f"- [{item['status']}] {item['title'][:36]} | "
            f"{extracted.get('start_at', '')} | {extracted.get('location_name', '')} | "
            f"{extracted.get('method', '')} | {item.get('error', '')[:40]}"
        )


if __name__ == "__main__":
    main()
