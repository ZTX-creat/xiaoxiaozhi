"""把通知正文结构化成活动草稿：优先用大模型，失败退回规则。"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import date, datetime

from ..config import Settings
from .fetcher import normalize

SYSTEM_PROMPT = """你是校园通知信息抽取器。用户会给你一条学校通知的标题、发布日期、作者和正文。
请判断它是否在通知一场"将要发生的、学生可以参加或旁听的活动"，并抽取结构化字段。

只输出一个 JSON 对象，不要解释，不要 markdown 代码块。字段：
{
  "is_activity": true 或 false,
  "title": "活动名称，不超过 60 字",
  "organizer": "主办方，例如 校工会；不确定就空字符串",
  "start_at": "YYYY-MM-DDTHH:MM，或 YYYY-MM-DD，或空字符串",
  "end_at": "同上，没有就空字符串",
  "location_name": "地点原文，没有就空字符串",
  "description": "不超过 100 字的活动简介",
  "confidence": 0 到 1 之间的小数
}

时间规则：
1. 正文常写“12月9日12:00”，年份取发布日期的年份；如果推算出的日期比发布日期早 30 天以上，说明是下一年。
2. 只有日期没有具体时间，start_at 只写到日期；连日期都没有就留空，并且 is_activity 为 false。
3. 报名截止时间不是活动开始时间，不要当成 start_at。
4. 讲座、比赛、培训、演出、展览、沙龙、会议都算活动；纯管理规定、名单公示、结果通报、招聘信息不算活动。"""

_DATE_TIME = re.compile(r"(\d{1,2})\s*月\s*(\d{1,2})\s*日[^0-9\n]{0,12}?(\d{1,2})\s*[:：]\s*(\d{2})")
_DATE_ONLY = re.compile(r"(\d{1,2})\s*月\s*(\d{1,2})\s*日")
_TIME_RANGE = re.compile(r"(\d{1,2})\s*[:：]\s*(\d{2})\s*[-—~至]\s*(\d{1,2})\s*[:：]\s*(\d{2})")
_LOCATION = re.compile(r"地点\s*[:：]\s*([^\s，。；;、]{2,30})")
_ORGANIZER = re.compile(r"([\u4e00-\u9fa5]{2,12}(?:工会|学院|团委|学生会|中心|处|部))")
_ACTIVITY_WORDS = re.compile(r"举办|讲座|比赛|活动|培训|演出|展览|沙龙|论坛|会议|报名")


@dataclass
class Extracted:
    is_activity: bool
    title: str = ""
    organizer: str = ""
    start_at: str = ""
    end_at: str = ""
    location_name: str = ""
    description: str = ""
    confidence: float = 0.0
    method: str = "heuristic"
    note: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


def _clean(value) -> str:
    return normalize(str(value or ""))


def _normalize_time(value: str) -> str:
    text = _clean(value).replace(" ", "T").replace("　", "")
    if not text:
        return ""
    text = text.replace("T", " ").replace("/", "-").replace(".", "-")
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            moment = datetime.strptime(text, fmt)
        except ValueError:
            continue
        if fmt == "%Y-%m-%d":
            return moment.date().isoformat()
        return moment.strftime("%Y-%m-%dT%H:%M")
    return ""


def _llm_extract(settings: Settings, *, title: str, published_at: date | None, body: str, author: str) -> Extracted:
    from ..agent.llm import DeepSeekClient

    user = (
        f"标题：{title}\n"
        f"发布日期：{published_at.isoformat() if published_at else '未知'}\n"
        f"作者：{author or '未知'}\n"
        f"正文：\n{body[:4000]}"
    )
    client = DeepSeekClient(settings)
    reply = client.chat(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
        ],
        tools=None,
        temperature=0,
    )
    content = (reply.get("content") or "").strip()
    if content.startswith("```"):
        content = re.sub(r"^```[a-zA-Z]*\n?", "", content)
        content = re.sub(r"\n?```$", "", content)
    start = content.find("{")
    end = content.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("模型没有返回 JSON")
    data = json.loads(content[start : end + 1])

    return Extracted(
        is_activity=bool(data.get("is_activity")),
        title=_clean(data.get("title"))[:200] or title,
        organizer=_clean(data.get("organizer"))[:120],
        start_at=_normalize_time(data.get("start_at", "")),
        end_at=_normalize_time(data.get("end_at", "")),
        location_name=_clean(data.get("location_name"))[:200],
        description=_clean(data.get("description"))[:500],
        confidence=float(data.get("confidence") or 0.0),
        method="llm",
    )


def _infer_year(month: int, day: int, published_at: date | None) -> int:
    base = published_at or date.today()
    try:
        candidate = date(base.year, month, day)
    except ValueError:
        return base.year
    if (base - candidate).days > 30:
        return base.year + 1
    return base.year


def _heuristic_extract(*, title: str, published_at: date | None, body: str, author: str) -> Extracted:
    text = f"{title}\n{body}"
    start_at = ""
    match = _DATE_TIME.search(text)
    if match:
        month, day, hour, minute = (int(match.group(i)) for i in range(1, 5))
        year = _infer_year(month, day, published_at)
        try:
            start_at = datetime(year, month, day, hour, minute).strftime("%Y-%m-%dT%H:%M")
        except ValueError:
            start_at = ""
    if not start_at:
        match = _DATE_ONLY.search(text)
        if match:
            month, day = int(match.group(1)), int(match.group(2))
            year = _infer_year(month, day, published_at)
            try:
                start_at = date(year, month, day).isoformat()
            except ValueError:
                start_at = ""

    end_at = ""
    range_match = _TIME_RANGE.search(text)
    if range_match and start_at and "T" in start_at:
        hour, minute = int(range_match.group(3)), int(range_match.group(4))
        try:
            end_dt = datetime.strptime(start_at, "%Y-%m-%dT%H:%M").replace(hour=hour, minute=minute)
            end_at = end_dt.strftime("%Y-%m-%dT%H:%M")
        except ValueError:
            end_at = ""

    location_match = _LOCATION.search(text)
    location = _clean(location_match.group(1)) if location_match else ""
    if location_match and location:
        # “地点：三期田径场三、报名办法” 这种，末尾的“三”是章节号
        tail = text[location_match.end() : location_match.end() + 2]
        if tail.startswith("、") and location[-1] in "一二三四五六七八九十":
            location = location[:-1]
    organizer = _clean(author)
    if not organizer:
        org_match = _ORGANIZER.search(text)
        organizer = _clean(org_match.group(1)) if org_match else ""

    is_activity = bool(start_at) and bool(_ACTIVITY_WORDS.search(title + body[:200]))
    return Extracted(
        is_activity=is_activity,
        title=title[:200],
        organizer=organizer[:120],
        start_at=start_at,
        end_at=end_at,
        location_name=location[:200],
        description=_clean(body)[:120],
        confidence=0.55 if is_activity else 0.2,
        method="heuristic",
    )


def extract_activity(
    settings: Settings,
    *,
    title: str,
    published_at: date | None,
    body: str,
    author: str = "",
) -> Extracted:
    if settings.llm_enabled:
        try:
            result = _llm_extract(settings, title=title, published_at=published_at, body=body, author=author)
            if result.is_activity and not result.start_at:
                result.is_activity = False
                result.note = "模型认为没有明确时间，先不生成草稿"
            return result
        except Exception as exc:  # noqa: BLE001
            result = _heuristic_extract(title=title, published_at=published_at, body=body, author=author)
            result.note = f"大模型抽取失败，已改用规则：{type(exc).__name__}"
            return result
    return _heuristic_extract(title=title, published_at=published_at, body=body, author=author)
