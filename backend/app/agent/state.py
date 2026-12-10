"""从历史消息中还原会话状态：待选活动、用户选择、提到过的地点。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .. import campus

_CN_DIGITS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
_ORDINAL_ARABIC = re.compile(r"第\s*(\d{1,2})(?:\s*[场个项条]|\s*$|活动|讲座|比赛)")
_BARE_ARABIC = re.compile(r"^\s*(\d{1,2})\s*(?:[场个项条])?\s*$")
_ORDINAL_CN = re.compile(r"第\s*([一二三四五六七八九十]{1,3})(?:\s*[场个项条]|活动|讲座|比赛|$)")


@dataclass
class SessionState:
    pending: list[dict] = field(default_factory=list)
    selection: dict | None = None
    mentioned_places: list[str] = field(default_factory=list)
    # 本轮已经通过报名/加入行程明确过的活动，路线护栏据此放行
    chosen_activity_id: int | None = None

    @property
    def awaiting_choice(self) -> bool:
        return len(self.pending) > 1 and self.selection is None


def _cn_to_int(text: str) -> int | None:
    if text == "十":
        return 10
    if text.startswith("十"):
        rest = _CN_DIGITS.get(text[1:], 0)
        return 10 + rest if text[1:] else 10
    if "十" in text:
        head, _, tail = text.partition("十")
        tens = _CN_DIGITS.get(head, 0) if head else 1
        ones = _CN_DIGITS.get(tail, 0) if tail else 0
        return tens * 10 + ones
    return _CN_DIGITS.get(text)


def _match_index(text: str) -> int | None:
    match = _ORDINAL_ARABIC.search(text) or _BARE_ARABIC.match(text)
    if match:
        return int(match.group(1))
    match = _ORDINAL_CN.search(text)
    if match:
        return _cn_to_int(match.group(1))
    return None


def resolve_selection(text: str, pending: list[dict]) -> dict | None:
    clean = (text or "").strip()
    if not clean or not pending:
        return None

    index = _match_index(clean)
    if index is not None and 1 <= index <= len(pending):
        return pending[index - 1]

    for item in pending:
        title = item.get("title", "")
        if len(title) >= 3 and (title in clean or clean in title):
            return item

    for item in pending:
        location = item.get("location_name", "")
        if len(location) >= 2 and location in clean:
            return item
    return None


def normalize_pending(result: dict) -> list[dict]:
    items = []
    for index, item in enumerate(result.get("activities", []), start=1):
        items.append(
            {
                "index": index,
                "id": item.get("id"),
                "title": item.get("title", ""),
                "organizer": item.get("organizer", ""),
                "start": item.get("start", ""),
                "end": item.get("end", ""),
                "start_at": item.get("start_at", ""),
                "end_at": item.get("end_at", ""),
                "location_id": item.get("location_id", ""),
                "location_name": item.get("location_name", ""),
            }
        )
    return items


def analyze(history: list[dict], user_text: str) -> SessionState:
    """history 元素形如 {"role":..., "content":..., "payload": {...}}。"""
    state = SessionState()
    pending: list[dict] | None = None

    for row in history:
        if row.get("role") != "tool":
            continue
        payload = row.get("payload") or {}
        name = payload.get("name")
        result = payload.get("result") or {}
        if name == "list_activities":
            pending = normalize_pending(result) if result.get("count", 0) else None
        elif name == "walk_route" and "error" not in result:
            pending = None

    state.pending = pending or []
    if len(state.pending) > 1:
        state.selection = resolve_selection(user_text, state.pending)

    texts = [row.get("content", "") for row in history if row.get("role") == "user"]
    texts.append(user_text)
    seen: list[str] = []
    for text in texts:
        for pid in campus.search_places(text):
            if pid not in seen:
                seen.append(pid)
    state.mentioned_places = seen[-3:]
    return state
