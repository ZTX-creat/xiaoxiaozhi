"""智能体可用工具：活动日历、校园步行路线。"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import campus, settings_store
from ..config import Settings
from ..models import Activity, ActivityIntent, Enrollment, Notification
from ..timeutil import format_time, now, today

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "list_activities",
            "description": "查询校园活动日历。可按日期、主办方、标题关键词筛选，日期不填默认今天。",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "日期，格式 YYYY-MM-DD，不填为今天"},
                    "organizer": {"type": "string", "description": "主办方，例如 工会、团委、计算机学院"},
                    "keyword": {"type": "string", "description": "活动标题关键词"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "walk_route",
            "description": "计算校园内从起点到终点的步行距离和预计时间，并给出分段路线。"
            "地点可以写楼栋编号或名称，例如 A3、G1、图书馆、体育馆、大学生活动中心。",
            "parameters": {
                "type": "object",
                "properties": {
                    "origin": {"type": "string", "description": "起点，例如 A3"},
                    "destination": {"type": "string", "description": "终点，例如 图书馆报告厅"},
                },
                "required": ["origin", "destination"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_intent",
            "description": "把一场活动加入“我要去”，根据起点到活动地点的步行时间算出出发时间，并设置出发提醒。",
            "parameters": {
                "type": "object",
                "properties": {
                    "activity_id": {"type": "integer", "description": "活动 id，来自 list_activities 返回结果"},
                    "origin": {"type": "string", "description": "用户当前位置，例如 A3；用户没说就留空"},
                    "remind_minutes_before": {
                        "type": "integer",
                        "description": "提前多少分钟提醒；用户没说就留空，默认按步行时间加 5 分钟",
                    },
                },
                "required": ["activity_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_my_intents",
            "description": "查看当前用户“我要去”的活动、出发时间和提醒时间。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_intent",
            "description": "取消某场活动“我要去”的记录和提醒。",
            "parameters": {
                "type": "object",
                "properties": {
                    "activity_id": {"type": "integer", "description": "要取消的活动 id"},
                },
                "required": ["activity_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "enroll_activity",
            "description": "在系统内报名一场开放报名的活动。有名额直接确认，名额满了进候补；这是系统内登记，不是学校官方报名。",
            "parameters": {
                "type": "object",
                "properties": {
                    "activity_id": {"type": "integer", "description": "活动 id，来自 list_activities 返回结果"},
                },
                "required": ["activity_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_enrollment",
            "description": "取消某场活动的系统内报名（如果是确认名额，会自动把候补第一位转正）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "activity_id": {"type": "integer", "description": "要取消报名的活动 id"},
                },
                "required": ["activity_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_my_enrollments",
            "description": "查看当前用户报名了哪些活动、是确认还是候补、候补排第几。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]

TOOL_LABELS = {
    "list_activities": "查询活动日历",
    "walk_route": "计算步行路线",
    "save_intent": "加入我要去",
    "list_my_intents": "查看我的行程",
    "cancel_intent": "取消行程",
    "enroll_activity": "系统内报名",
    "cancel_enrollment": "取消报名",
    "list_my_enrollments": "查看我的报名",
}


@dataclass
class ToolContext:
    db: Session
    settings: Settings
    state: object
    user_text: str = ""
    user_id: int = 0


@dataclass
class ToolExecution:
    name: str
    label: str
    arguments: dict
    result: dict
    ok: bool = True
    latency_ms: int = 0

    def as_step(self) -> dict:
        return {
            "kind": "tool",
            "name": self.name,
            "label": self.label,
            "arguments": self.arguments,
            "result": self.result,
            "latency_ms": self.latency_ms,
            "ok": self.ok,
        }


def activity_brief(activity: Activity, index: int | None = None) -> dict:
    item = {
        "id": activity.id,
        "title": activity.title,
        "organizer": activity.organizer,
        "date": activity.start_at.strftime("%Y-%m-%d"),
        "start": format_time(activity.start_at),
        "end": format_time(activity.end_at) if activity.end_at else "",
        "start_at": activity.start_at.isoformat(timespec="minutes"),
        "end_at": activity.end_at.isoformat(timespec="minutes") if activity.end_at else "",
        "location_id": activity.location_id,
        "location_name": activity.location_name,
        "description": activity.description[:120],
        "is_demo": activity.is_demo,
        "source_url": activity.source_url,
        "source_type": activity.source_type,
        "enroll_enabled": activity.enroll_enabled,
        "capacity": activity.capacity,
        "enroll_deadline": activity.enroll_deadline.isoformat(timespec="minutes") if activity.enroll_deadline else "",
    }
    if index is not None:
        item["index"] = index
    return item


def _parse_date(value: str | None) -> datetime:
    if not value:
        return datetime.combine(today(), datetime.min.time())
    try:
        return datetime.strptime(str(value).strip(), "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(f"日期格式不对：{value}，应为 YYYY-MM-DD") from exc


def list_activities(ctx: ToolContext, arguments: dict) -> dict:
    day = _parse_date(arguments.get("date"))
    organizer = str(arguments.get("organizer") or "").strip()
    keyword = str(arguments.get("keyword") or "").strip()

    stmt = select(Activity).where(
        Activity.status == "published",
        Activity.start_at >= day,
        Activity.start_at < day + timedelta(days=1),
    )
    if organizer:
        stmt = stmt.where(Activity.organizer.contains(organizer))
    if keyword:
        stmt = stmt.where(Activity.title.contains(keyword))
    stmt = stmt.order_by(Activity.start_at).limit(20)

    rows = list(ctx.db.scalars(stmt))
    activities = [activity_brief(row, index=i + 1) for i, row in enumerate(rows)]
    result: dict = {"date": day.strftime("%Y-%m-%d"), "count": len(activities), "activities": activities}
    if not activities:
        result["hint"] = "这一天没有符合条件的活动，可以换一天或去掉主办方/关键词再查。"
    return result


def _lookup_activity_location(ctx: ToolContext, text: str) -> str | None:
    clean = text.strip()
    if not clean:
        return None
    stmt = (
        select(Activity)
        .where(
            Activity.status == "published",
            (Activity.location_name == clean) | (Activity.title == clean),
        )
        .order_by(Activity.start_at.desc())
        .limit(1)
    )
    row = ctx.db.scalars(stmt).first()
    if row and row.location_id:
        return row.location_id
    return None


def walk_route(ctx: ToolContext, arguments: dict) -> dict:
    origin_text = str(arguments.get("origin") or "").strip()
    destination_text = str(arguments.get("destination") or "").strip()

    origin = campus.resolve_place(origin_text)
    if not origin:
        return {
            "error": f"没认出起点「{origin_text}」",
            "suggestions": campus.suggestions(origin_text),
            "hint": "请让用户确认起点，或从候选地点中选择。",
        }

    destination = campus.resolve_place(destination_text) or _lookup_activity_location(ctx, destination_text)
    if not destination:
        return {
            "error": f"没认出终点「{destination_text}」",
            "suggestions": campus.suggestions(destination_text),
            "hint": "请让用户确认活动地点，或从候选地点中选择。",
        }

    # 多场活动还没选时，不允许直接把"某场活动的场地"当成目标，先让用户选
    chosen_location = None
    chosen_id = getattr(ctx.state, "chosen_activity_id", None)
    if chosen_id:
        chosen = ctx.db.get(Activity, chosen_id)
        chosen_location = chosen.location_id if chosen else None

    if (
        len(getattr(ctx.state, "pending", []) or []) > 1
        and getattr(ctx.state, "selection", None) is None
        and destination not in campus.search_places(ctx.user_text)
        and destination != chosen_location
    ):
        pending_locations = {item["location_id"] for item in ctx.state.pending if item.get("location_id")}
        if destination in pending_locations:
            return {
                "error": "用户还没决定去哪一场活动",
                "hint": "先让用户在待选活动里选一场，再计算路线。",
            }

    speed = settings_store.get_int(ctx.db, "walking_speed_m_per_min", ctx.settings.walking_speed_m_per_min)
    data = campus.route(origin, destination, speed)
    data["summary"] = (
        f"步行约 {data['minutes']} 分钟，约 {data['distance_m']} 米"
        f"（按 {speed} 米/分钟估算）"
    )
    data["note"] = "校园示意图估算，不是实时导航，请以现场道路和指示牌为准。"
    return data


def _intent_item(intent: ActivityIntent, activity: Activity) -> dict:
    return {
        "intent_id": intent.id,
        "activity_id": activity.id,
        "title": activity.title,
        "start": activity.start_at.strftime("%Y-%m-%d %H:%M"),
        "location": activity.location_name,
        "origin": campus.PLACES.get(intent.origin_place_id, {}).get("name", ""),
        "walk_minutes": intent.walk_minutes,
        "depart_at": intent.depart_at.strftime("%H:%M") if intent.depart_at else "",
        "remind_at": intent.remind_at.strftime("%Y-%m-%d %H:%M") if intent.remind_at else "",
    }


def save_intent(ctx: ToolContext, arguments: dict) -> dict:
    if not ctx.user_id:
        return {"error": "没有登录用户，无法保存行程"}
    try:
        activity_id = int(arguments.get("activity_id"))
    except (TypeError, ValueError):
        return {"error": "缺少活动 id，请先查活动"}

    activity = ctx.db.get(Activity, activity_id)
    if activity is None or activity.status != "published":
        return {"error": f"没找到 id={activity_id} 的已发布活动", "hint": "先调用 list_activities 确认活动 id"}

    current = now()
    if activity.start_at <= current:
        return {"error": "这场活动已经开始或结束了，没法再设出发提醒"}

    origin_text = str(arguments.get("origin") or "").strip()
    origin = campus.resolve_place(origin_text) if origin_text else None
    if origin_text and not origin:
        return {
            "error": f"没认出起点「{origin_text}」",
            "suggestions": campus.suggestions(origin_text),
            "hint": "请让用户确认从哪出发，或用地点库里的名称。",
        }

    walk_minutes = 0
    if origin and activity.location_id:
        try:
            walk_minutes = campus.route(
                origin,
                activity.location_id,
                settings_store.get_int(
                    ctx.db, "walking_speed_m_per_min", ctx.settings.walking_speed_m_per_min
                ),
            )["minutes"]
        except ValueError:
            walk_minutes = 0

    remind_arg = arguments.get("remind_minutes_before")
    if remind_arg in (None, ""):
        extra = settings_store.get_int(ctx.db, "reminder_extra_minutes", 5)
        remind_minutes = walk_minutes + extra if walk_minutes else 30
    else:
        try:
            remind_minutes = max(0, min(int(remind_arg), 24 * 60))
        except (TypeError, ValueError):
            remind_minutes = 30

    depart_at = activity.start_at - timedelta(minutes=walk_minutes) if walk_minutes else None
    remind_at = activity.start_at - timedelta(minutes=remind_minutes)

    intent = ctx.db.scalar(
        select(ActivityIntent).where(
            ActivityIntent.user_id == ctx.user_id,
            ActivityIntent.activity_id == activity.id,
            ActivityIntent.status == "going",
        )
    )
    if intent is None:
        intent = ActivityIntent(user_id=ctx.user_id, activity_id=activity.id)
        ctx.db.add(intent)
    intent.status = "going"
    intent.origin_place_id = origin or ""
    intent.walk_minutes = walk_minutes
    intent.remind_minutes_before = remind_minutes
    intent.depart_at = depart_at
    intent.remind_at = remind_at
    intent.reminded_at = None
    ctx.db.commit()
    ctx.state.chosen_activity_id = activity.id

    result = {
        "ok": True,
        "intent_id": intent.id,
        "activity_id": activity.id,
        "title": activity.title,
        "start": activity.start_at.strftime("%Y-%m-%d %H:%M"),
        "location": activity.location_name,
        "origin": campus.PLACES[origin]["name"] if origin else "",
        "walk_minutes": walk_minutes,
        "depart_at": depart_at.strftime("%Y-%m-%d %H:%M") if depart_at else "",
        "remind_at": remind_at.strftime("%Y-%m-%d %H:%M"),
        "remind_minutes_before": remind_minutes,
        "reminder_note": "到点会在站内通知里提醒",
    }

    if remind_at <= current:
        ctx.db.add(
            Notification(
                user_id=ctx.user_id,
                kind="reminder",
                title=f"该出发了：{activity.title}"[:200],
                body=(
                    f"{activity.start_at.strftime('%H:%M')} 在 {activity.location_name or '活动地点'} 开始，"
                    f"步行约 {walk_minutes} 分钟。"
                ),
                activity_id=activity.id,
                intent_id=intent.id,
            )
        )
        intent.reminded_at = current
        ctx.db.commit()
        result["reminder_note"] = "提醒时间已经过了，我直接发了一条站内提醒"

    return result


def list_my_intents(ctx: ToolContext, arguments: dict) -> dict:
    if not ctx.user_id:
        return {"error": "没有登录用户"}
    stmt = (
        select(ActivityIntent, Activity)
        .join(Activity, Activity.id == ActivityIntent.activity_id)
        .where(
            ActivityIntent.user_id == ctx.user_id,
            ActivityIntent.status == "going",
            Activity.start_at >= now() - timedelta(hours=2),
        )
        .order_by(Activity.start_at)
    )
    items = [_intent_item(intent, activity) for intent, activity in ctx.db.execute(stmt).all()]
    result: dict = {"count": len(items), "items": items}
    if not items:
        result["hint"] = "用户还没有标记“我要去”的活动。"
    return result


def cancel_intent(ctx: ToolContext, arguments: dict) -> dict:
    if not ctx.user_id:
        return {"error": "没有登录用户"}
    try:
        activity_id = int(arguments.get("activity_id"))
    except (TypeError, ValueError):
        return {"error": "缺少活动 id"}
    intent = ctx.db.scalar(
        select(ActivityIntent).where(
            ActivityIntent.user_id == ctx.user_id,
            ActivityIntent.activity_id == activity_id,
            ActivityIntent.status == "going",
        )
    )
    if intent is None:
        return {"error": "没有找到这场活动的“我要去”记录"}
    intent.status = "cancelled"
    ctx.db.commit()
    return {"ok": True, "activity_id": activity_id, "message": "已取消，出发提醒也一并取消"}


def _enrollment_position(db: Session, enrollment: Enrollment) -> int | None:
    if enrollment.status != "waitlist":
        return None
    count = db.scalar(
        select(func.count(Enrollment.id)).where(
            Enrollment.activity_id == enrollment.activity_id,
            Enrollment.status == "waitlist",
            Enrollment.id <= enrollment.id,
        )
    )
    return int(count or 1)


def _enrollment_item(db: Session, enrollment: Enrollment, activity: Activity) -> dict:
    return {
        "enrollment_id": enrollment.id,
        "activity_id": activity.id,
        "title": activity.title,
        "start": activity.start_at.strftime("%Y-%m-%d %H:%M"),
        "location": activity.location_name,
        "status": enrollment.status,
        "position": _enrollment_position(db, enrollment),
        "capacity": activity.capacity,
    }


def enroll_activity(ctx: ToolContext, arguments: dict) -> dict:
    if not ctx.user_id:
        return {"error": "没有登录用户，无法报名"}
    try:
        activity_id = int(arguments.get("activity_id"))
    except (TypeError, ValueError):
        return {"error": "缺少活动 id，请先查活动"}

    activity = ctx.db.get(Activity, activity_id)
    if activity is None or activity.status != "published":
        return {"error": f"没找到 id={activity_id} 的已发布活动"}
    if not activity.enroll_enabled:
        return {"error": "这场活动没有开放系统内报名", "hint": "可以直接说“我要去”，添加行程和提醒。"}

    current = now()
    if activity.start_at <= current:
        return {"error": "这场活动已经开始或结束了"}
    if activity.enroll_deadline and activity.enroll_deadline <= current:
        return {"error": f"报名已截止（{activity.enroll_deadline:%m-%d %H:%M}）"}

    existing = ctx.db.scalar(
        select(Enrollment).where(
            Enrollment.user_id == ctx.user_id, Enrollment.activity_id == activity.id
        )
    )
    confirmed_count = int(
        ctx.db.scalar(
            select(func.count(Enrollment.id)).where(
                Enrollment.activity_id == activity.id, Enrollment.status == "confirmed"
            )
        )
        or 0
    )

    if existing and existing.status == "confirmed":
        return {
            "ok": True,
            "already": True,
            "activity_id": activity.id,
            "title": activity.title,
            "status": "confirmed",
            "capacity": activity.capacity,
            "remaining": None if activity.capacity is None else max(activity.capacity - confirmed_count, 0),
            "note": "之前已经报名成功，不用重复报名。",
        }
    if existing and existing.status == "waitlist":
        return {
            "ok": True,
            "already": True,
            "activity_id": activity.id,
            "title": activity.title,
            "status": "waitlist",
            "position": _enrollment_position(ctx.db, existing),
            "note": "已经在候补队列里了。",
        }

    status = "confirmed"
    if activity.capacity is not None and confirmed_count >= activity.capacity:
        status = "waitlist"

    if existing is not None:
        existing.status = status
        enrollment = existing
    else:
        enrollment = Enrollment(user_id=ctx.user_id, activity_id=activity.id, status=status)
        ctx.db.add(enrollment)
    ctx.db.commit()
    ctx.db.refresh(enrollment)
    ctx.state.chosen_activity_id = activity.id

    remaining = None
    if activity.capacity is not None:
        remaining = max(activity.capacity - confirmed_count - (1 if status == "confirmed" else 0), 0)

    result = {
        "ok": True,
        "enrollment_id": enrollment.id,
        "activity_id": activity.id,
        "title": activity.title,
        "start": activity.start_at.strftime("%Y-%m-%d %H:%M"),
        "location": activity.location_name,
        "status": status,
        "capacity": activity.capacity,
        "remaining": remaining,
        "deadline": activity.enroll_deadline.strftime("%Y-%m-%d %H:%M") if activity.enroll_deadline else "",
        "note": "系统内报名成功，不代表学校官方报名结果。",
    }
    if status == "waitlist":
        result["position"] = _enrollment_position(ctx.db, enrollment)
        result["note"] = "名额已满，已进入候补；有人取消会自动转正并通知你。"
    return result


def cancel_enrollment(ctx: ToolContext, arguments: dict) -> dict:
    if not ctx.user_id:
        return {"error": "没有登录用户"}
    try:
        activity_id = int(arguments.get("activity_id"))
    except (TypeError, ValueError):
        return {"error": "缺少活动 id"}

    enrollment = ctx.db.scalar(
        select(Enrollment).where(
            Enrollment.user_id == ctx.user_id, Enrollment.activity_id == activity_id
        )
    )
    if enrollment is None or enrollment.status == "cancelled":
        return {"error": "没有找到这场活动的有效报名"}

    was_confirmed = enrollment.status == "confirmed"
    enrollment.status = "cancelled"
    ctx.db.commit()

    promoted = None
    activity = ctx.db.get(Activity, activity_id)
    if was_confirmed and activity is not None:
        waiting = ctx.db.scalar(
            select(Enrollment)
            .where(Enrollment.activity_id == activity_id, Enrollment.status == "waitlist")
            .order_by(Enrollment.id)
        )
        if waiting is not None:
            waiting.status = "confirmed"
            ctx.db.add(
                Notification(
                    user_id=waiting.user_id,
                    kind="enrollment",
                    title=f"候补转正：{activity.title}"[:200],
                    body=f"{activity.start_at:%m-%d %H:%M} 在 {activity.location_name} 开始，你的候补名额已转为确认。",
                    activity_id=activity.id,
                )
            )
            ctx.db.commit()
            promoted = waiting.user_id

    return {
        "ok": True,
        "activity_id": activity_id,
        "promoted": promoted is not None,
        "message": "已取消报名" + ("，候补第一位已自动转正。" if promoted else "。"),
    }


def list_my_enrollments(ctx: ToolContext, arguments: dict) -> dict:
    if not ctx.user_id:
        return {"error": "没有登录用户"}
    stmt = (
        select(Enrollment, Activity)
        .join(Activity, Activity.id == Enrollment.activity_id)
        .where(
            Enrollment.user_id == ctx.user_id,
            Enrollment.status.in_(("confirmed", "waitlist")),
            Activity.start_at >= now() - timedelta(hours=2),
        )
        .order_by(Activity.start_at)
    )
    items = [_enrollment_item(ctx.db, enrollment, activity) for enrollment, activity in ctx.db.execute(stmt).all()]
    result: dict = {"count": len(items), "items": items}
    if not items:
        result["hint"] = "用户还没有报名任何活动。"
    return result


_HANDLERS = {
    "list_activities": list_activities,
    "walk_route": walk_route,
    "save_intent": save_intent,
    "list_my_intents": list_my_intents,
    "cancel_intent": cancel_intent,
    "enroll_activity": enroll_activity,
    "cancel_enrollment": cancel_enrollment,
    "list_my_enrollments": list_my_enrollments,
}


def execute_tool(ctx: ToolContext, name: str, arguments: dict) -> ToolExecution:
    started = time.perf_counter()
    handler = _HANDLERS.get(name)
    if handler is None:
        return ToolExecution(
            name=name,
            label=name,
            arguments=arguments,
            result={"error": f"未知工具：{name}"},
            ok=False,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
    try:
        result = handler(ctx, arguments)
        ok = "error" not in result
    except ValueError as exc:
        result = {"error": str(exc)}
        ok = False
    except Exception as exc:  # noqa: BLE001
        result = {"error": f"工具执行失败：{exc}"}
        ok = False
    return ToolExecution(
        name=name,
        label=TOOL_LABELS.get(name, name),
        arguments=arguments,
        result=result,
        ok=ok,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
