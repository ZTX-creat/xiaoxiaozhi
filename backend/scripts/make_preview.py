"""生成一张可直接截图的对话页：预置令牌 + 一段真实的两轮对话。

用法（后端已在 8080 运行时）：
    python scripts/make_preview.py
生成 frontend/dist/__preview.html，截图后请删除。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8080"
DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
INDEX = DIST / "index.html"
PREVIEW = DIST / "__preview.html"


def main() -> None:
    client = httpx.Client(base_url=BASE, timeout=180)
    login = client.post("/api/auth/login", json={"username": "admin", "password": "admin123456"})
    login.raise_for_status()
    data = login.json()
    token = data["token"]
    headers = {"Authorization": f"Bearer {token}"}

    session = client.post("/api/chat/sessions", headers=headers).json()
    sid = session["id"]

    question = "今天学校工会有啥活动吗？有的话我从 A3 多久能到活动现场？"
    first = client.post(f"/api/chat/sessions/{sid}/turns", headers=headers, json={"message": question}).json()
    if not first.get("choices"):
        print("没有拿到选项，先不生成预览：", first.get("answer", "")[:120])
        sys.exit(1)

    second = client.post(f"/api/chat/sessions/{sid}/turns", headers=headers, json={"message": "第二场"}).json()
    print("会话:", sid)
    print("回答:", second["answer"][:120].replace("\n", " "))
    print("工具:", [step["name"] for step in second["steps"]])

    html = INDEX.read_text(encoding="utf-8")
    path = sys.argv[1] if len(sys.argv) > 1 else "/"
    inject = (
        f"<script>localStorage.setItem('xxz.token', {json.dumps(token)});"
        f"history.replaceState(null, '', {json.dumps(path)});</script>"
    )
    html = html.replace("</head>", f"{inject}</head>")
    PREVIEW.write_text(html, encoding="utf-8")
    print("已生成:", PREVIEW, "目标路径:", path)


if __name__ == "__main__":
    main()
