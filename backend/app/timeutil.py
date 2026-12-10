"""统一时区工具：全站按北京时间处理，数据库存不带时区的本地时间。"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

CHINA_TZ = ZoneInfo("Asia/Shanghai")
WEEKDAYS = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]


def now() -> datetime:
    return datetime.now(CHINA_TZ).replace(tzinfo=None)


def today() -> date:
    return now().date()


def format_dt(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.strftime("%Y-%m-%d %H:%M")


def format_time(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.strftime("%H:%M")


def human_day(value: date) -> str:
    return f"{value.isoformat()} {WEEKDAYS[value.weekday()]}"


def human_relative_day(value: date) -> str:
    delta = (value - today()).days
    if delta == 0:
        return "今天"
    if delta == 1:
        return "明天"
    if delta == -1:
        return "昨天"
    return human_day(value)
