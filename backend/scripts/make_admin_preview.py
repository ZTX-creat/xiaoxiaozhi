"""只生成管理端预览页（不跑演示对话），用于截图/核对。"""

from __future__ import annotations

import json
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8080"
DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
PREVIEW = DIST / "__preview.html"


def main() -> None:
    client = httpx.Client(base_url=BASE, timeout=30)
    data = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123456"}
    ).json()
    html = (DIST / "index.html").read_text(encoding="utf-8")
    inject = (
        f"<script>localStorage.setItem('xxz.token', {json.dumps(data['token'])});"
        "history.replaceState(null, '', '/admin');</script>"
    )
    PREVIEW.write_text(html.replace("</head>", f"{inject}</head>"), encoding="utf-8")
    print("已生成:", PREVIEW)


if __name__ == "__main__":
    main()
