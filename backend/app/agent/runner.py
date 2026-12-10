"""ReAct 智能体主循环：模型决策 → 调工具 → 看结果 → 再决策，直到给出回答。"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from .. import campus
from ..config import Settings
from ..timeutil import WEEKDAYS, today
from . import prompts
from .llm import DeepSeekClient, LLMError
from .state import SessionState, analyze, normalize_pending, resolve_selection
from .tools import TOOL_SCHEMAS, ToolContext, execute_tool

MAX_HISTORY_ROWS = 30
MAX_STEPS = 6
_MINUTES_PATTERN = re.compile(r"\d+\s*(分钟|min)")
_NUDGE = (
    "[系统校验] 你刚才的回答里出现了具体分钟数，但本轮没有成功调用 walk_route。"
    "请不要凭印象给时间：需要的话现在调用 walk_route；拿不到结果就说明无法估算。"
)


@dataclass
class TurnResult:
    answer: str
    steps: list[dict] = field(default_factory=list)
    choices: list[dict] = field(default_factory=list)
    model: str = ""
    fallback: bool = False
    elapsed_ms: int = 0
    trace: list[dict] = field(default_factory=list)
    error: str = ""


def _to_openai(row: dict) -> dict | None:
    role = row.get("role")
    payload = row.get("payload") or {}
    content = row.get("content") or ""
    if role == "assistant":
        calls = payload.get("tool_calls")
        if calls:
            return {"role": "assistant", "content": content, "tool_calls": calls}
        return {"role": "assistant", "content": content}
    if role == "tool":
        return {
            "role": "tool",
            "tool_call_id": payload.get("tool_call_id", ""),
            "name": payload.get("name", ""),
            "content": content,
        }
    if role == "user":
        return {"role": "user", "content": content}
    return None


def _choice(item: dict) -> dict:
    return {
        "index": item["index"],
        "id": item["id"],
        "title": item["title"],
        "organizer": item.get("organizer", ""),
        "start_at": item.get("start_at") or f"{today().isoformat()}T{item.get('start', '00:00')}",
        "end_at": item.get("end_at") or None,
        "location_name": item.get("location_name", ""),
    }


def _choices_for(state: SessionState) -> list[dict]:
    if not state.awaiting_choice:
        return []
    return [_choice(item) for item in state.pending]


def run_turn(
    db: Session,
    settings: Settings,
    history: list[dict],
    user_text: str,
    user_id: int = 0,
) -> TurnResult:
    started = time.perf_counter()
    state = analyze(history, user_text)

    if not settings.llm_enabled:
        result = _fallback(db, settings, state, user_text, user_id)
        result.error = "未配置 LLM_API_KEY"
        result.fallback = True
        result.model = "local-rule"
        result.elapsed_ms = int((time.perf_counter() - started) * 1000)
        return result

    try:
        result = _react(db, settings, state, history, user_text, user_id)
        result.model = settings.llm_model
    except LLMError as exc:
        result = _fallback(db, settings, state, user_text, user_id)
        result.fallback = True
        result.error = str(exc)
        result.model = "local-rule"
        result.answer = f"（大模型暂时不可用：{exc}。下面先用本地规则给你结果。）\n\n{result.answer}"

    # 用"历史 + 本轮工具结果"重新推导状态，这样第一轮查到的多场活动也能立刻变成可选项
    merged = list(history) + [
        {"role": row["role"], "content": row.get("content", ""), "payload": row.get("payload") or {}}
        for row in result.trace
    ]
    result.choices = _choices_for(analyze(merged, user_text))
    result.elapsed_ms = int((time.perf_counter() - started) * 1000)
    return result


def _react(
    db: Session,
    settings: Settings,
    state: SessionState,
    history: list[dict],
    user_text: str,
    user_id: int = 0,
) -> TurnResult:
    client = DeepSeekClient(settings)
    messages: list[dict] = [{"role": "system", "content": prompts.build_system_prompt(settings, state)}]
    for row in history[-MAX_HISTORY_ROWS:]:
        converted = _to_openai(row)
        if converted:
            messages.append(converted)
    messages.append({"role": "user", "content": user_text})

    ctx = ToolContext(db=db, settings=settings, state=state, user_text=user_text, user_id=user_id)
    steps: list[dict] = []
    trace: list[dict] = []
    used_route = False
    nudges = 0
    answer = ""

    for _ in range(min(settings.llm_max_steps, MAX_STEPS) + 2):
        reply = client.chat(messages, TOOL_SCHEMAS)
        calls = reply.get("tool_calls") or []

        if not calls:
            candidate = (reply.get("content") or "").strip()
            if _MINUTES_PATTERN.search(candidate) and not used_route and nudges < 1:
                nudges += 1
                messages.append({"role": "assistant", "content": candidate})
                messages.append({"role": "user", "content": _NUDGE})
                continue
            answer = candidate
            break

        messages.append(
            {"role": "assistant", "content": reply.get("content") or "", "tool_calls": calls}
        )
        trace.append({"role": "assistant", "content": "", "payload": {"tool_calls": calls}})

        for call in calls:
            name = call.get("function", {}).get("name", "")
            try:
                arguments = json.loads(call.get("function", {}).get("arguments") or "{}")
            except json.JSONDecodeError:
                arguments = {}
            execution = execute_tool(ctx, name, arguments)
            steps.append(execution.as_step())
            if name == "walk_route" and execution.ok:
                used_route = True
            content = json.dumps(execution.result, ensure_ascii=False)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id", ""),
                    "name": name,
                    "content": content,
                }
            )
            trace.append(
                {
                    "role": "tool",
                    "content": content,
                    "payload": {
                        "tool_call_id": call.get("id", ""),
                        "name": name,
                        "result": execution.result,
                    },
                }
            )

    if not answer:
        answer = "抱歉，这个问题我尝试了几步仍没理清，可以换个说法再问一次吗？"

    return TurnResult(answer=answer, steps=steps, trace=trace)


# ---------------------------------------------------------------- 本地兜底


def _origin_for(state: SessionState, activity: dict | None) -> str | None:
    location_id = (activity or {}).get("location_id")
    for pid in reversed(state.mentioned_places):
        if pid != location_id:
            return pid
    return None


def _guess_organizer(text: str) -> str:
    for name in ("工会", "团委", "学生会", "计算机学院", "软件学院", "图书馆"):
        if name in text:
            return name
    return ""


def _fallback(
    db: Session,
    settings: Settings,
    state: SessionState,
    user_text: str,
    user_id: int = 0,
) -> TurnResult:
    ctx = ToolContext(db=db, settings=settings, state=state, user_text=user_text, user_id=user_id)
    steps: list[dict] = []
    trace: list[dict] = []

    def call(name: str, arguments: dict):
        execution = execute_tool(ctx, name, arguments)
        steps.append(execution.as_step())
        call_id = f"local_{name}_{len(steps)}"
        trace.append(
            {
                "role": "assistant",
                "content": "",
                "payload": {
                    "tool_calls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)},
                        }
                    ]
                },
            }
        )
        trace.append(
            {
                "role": "tool",
                "content": json.dumps(execution.result, ensure_ascii=False),
                "payload": {"tool_call_id": call_id, "name": name, "result": execution.result},
            }
        )
        return execution.result

    if not state.pending:
        organizer = _guess_organizer(user_text)
        result = call("list_activities", {"organizer": organizer} if organizer else {})
        if "error" not in result and result.get("count", 0):
            state.pending = normalize_pending(result)
            state.selection = resolve_selection(user_text, state.pending)

    pending = state.pending

    if pending and len(pending) > 1 and not state.selection:
        lines = [f"今天{('「' + pending[0]['organizer'] + '」') if pending[0].get('organizer') else ''}有 {len(pending)} 场活动："]
        for item in pending:
            lines.append(
                f"{item['index']}. {item['title']}｜{item['start']}-{item['end']}｜{item['location_name']}"
            )
        lines.append("你想去哪一场？选好之后我帮你算从你现在位置走过去的步行时间。")
        return TurnResult(answer="\n".join(lines), steps=steps, trace=trace)

    activity = state.selection or (pending[0] if pending else None)
    if activity is None:
        return TurnResult(
            answer="今天没查到符合条件的活动。可以换个日期，或者告诉我是哪个主办方的活动。",
            steps=steps,
            trace=trace,
        )

    origin = _origin_for(state, activity)
    if not origin:
        return TurnResult(
            answer=(
                f"查到「{activity['title']}」，{activity['start']}-{activity['end']}，地点在{activity['location_name']}。"
                "你现在在哪个楼？告诉我起点，我帮你算走过去要多久。"
            ),
            steps=steps,
            trace=trace,
        )

    route = call("walk_route", {"origin": campus.PLACES[origin]["name"], "destination": activity["location_name"]})
    if "error" in route:
        return TurnResult(
            answer=f"「{activity['title']}」在{activity['location_name']}，但路线没算出来：{route['error']}。",
            steps=steps,
            trace=trace,
        )

    path = " → ".join([route["origin"]["name"], *[step["to"] for step in route["steps"]]])
    return TurnResult(
        answer=(
            f"「{activity['title']}」{activity['start']} 开始，地点在{activity['location_name']}。\n"
            f"从{route['origin']['name']}步行过去约 {route['minutes']} 分钟（{route['distance_m']} 米），"
            f"路线：{path}。校园示意图估算，不是实时导航。"
        ),
        steps=steps,
        trace=trace,
    )
