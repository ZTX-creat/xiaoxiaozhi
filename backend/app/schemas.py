"""接口出入参模型。"""

from datetime import date, datetime

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    password: str = Field(min_length=6, max_length=64)
    display_name: str = Field(default="", max_length=32)
    college: str = Field(default="", max_length=64)
    grade: str = Field(default="", max_length=32)


class LoginIn(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    display_name: str
    role: str
    college: str = ""
    grade: str = ""
    disabled: bool = False

    model_config = {"from_attributes": True}


class TokenOut(BaseModel):
    token: str
    user: UserOut


class ActivityIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    organizer: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=2000)
    start_at: datetime
    end_at: datetime | None = None
    location_id: str = Field(default="", max_length=64)
    location_name: str = Field(default="", max_length=200)
    status: str = Field(default="published", pattern=r"^(published|draft|expired)$")
    is_demo: bool = False
    source_url: str = Field(default="", max_length=500)
    enroll_enabled: bool = False
    capacity: int | None = Field(default=None, ge=0, le=10000)
    enroll_deadline: datetime | None = None


class ActivityOut(BaseModel):
    id: int
    title: str
    organizer: str
    description: str
    start_at: datetime
    end_at: datetime | None
    location_id: str
    location_name: str
    status: str
    is_demo: bool
    source_url: str
    enroll_enabled: bool = False
    capacity: int | None = None
    enroll_deadline: datetime | None = None
    extra_sources: list[str] | None = None

    model_config = {"from_attributes": True}


class PlaceOut(BaseModel):
    id: str
    name: str
    zone: str
    aliases: list[str]


class RouteStepOut(BaseModel):
    instruction: str
    distance_m: int
    to: str = ""


class RouteOut(BaseModel):
    origin: PlaceOut | dict
    destination: PlaceOut | dict
    distance_m: int
    minutes: int
    steps: list[dict]
    approximate: bool = True


class ChatTurnIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class StepOut(BaseModel):
    kind: str = "tool"
    name: str
    label: str = ""
    arguments: dict = {}
    result: dict = {}
    latency_ms: int = 0
    ok: bool = True


class ChoiceOut(BaseModel):
    index: int
    id: int
    title: str
    organizer: str = ""
    start_at: datetime
    end_at: datetime | None = None
    location_name: str = ""


class ChatTurnOut(BaseModel):
    session_id: int
    answer: str
    steps: list[StepOut] = []
    choices: list[ChoiceOut] = []
    model: str = ""
    elapsed_ms: int = 0
    fallback: bool = False


class SessionOut(BaseModel):
    id: int
    title: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    payload: dict | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SessionDetailOut(BaseModel):
    session: SessionOut
    messages: list[MessageOut]


class ActivityBatchIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)
    action: str = Field(pattern=r"^(publish|expire|delete)$")


class CrawlSourceIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    list_url: str = Field(min_length=8, max_length=500)
    item_xpath: str = Field(default="", max_length=500)
    title_xpath: str = Field(default="", max_length=500)
    link_xpath: str = Field(default="", max_length=500)
    meta_xpath: str = Field(default="", max_length=500)
    detail_title_xpath: str = Field(default="", max_length=500)
    detail_body_xpath: str = Field(default="", max_length=500)
    keywords: str = Field(default="", max_length=300)
    enabled: bool = True
    max_items: int = Field(default=20, ge=1, le=50)


class CrawlSourceUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    list_url: str | None = Field(default=None, max_length=500)
    item_xpath: str | None = Field(default=None, max_length=500)
    title_xpath: str | None = Field(default=None, max_length=500)
    link_xpath: str | None = Field(default=None, max_length=500)
    meta_xpath: str | None = Field(default=None, max_length=500)
    detail_title_xpath: str | None = Field(default=None, max_length=500)
    detail_body_xpath: str | None = Field(default=None, max_length=500)
    keywords: str | None = Field(default=None, max_length=300)
    enabled: bool | None = None
    max_items: int | None = Field(default=None, ge=1, le=50)


class CrawlRunLogOut(BaseModel):
    id: int
    status: str
    fetched: int
    new_items: int
    skipped: int
    failed: int
    not_activity: int
    message: str
    created_at: datetime

    model_config = {"from_attributes": True}


class CrawlSourceOut(BaseModel):
    id: int
    name: str
    list_url: str
    enabled: bool
    max_items: int
    keywords: str = ""
    last_run_at: datetime | None = None
    last_status: str = ""
    last_message: str = ""
    pending_count: int = 0


class CrawlItemOut(BaseModel):
    id: int
    source_id: int
    url: str
    title: str
    published_at: date | None = None
    status: str
    extracted: dict | None = None
    error: str = ""
    activity_id: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class CrawlRunOut(BaseModel):
    source_id: int
    name: str
    fetched: int
    new_items: int
    skipped: int
    failed: int
    not_activity: int
    message: str


class IntentOut(BaseModel):
    id: int
    activity_id: int
    title: str
    organizer: str = ""
    start_at: datetime
    end_at: datetime | None = None
    location_name: str = ""
    origin_name: str = ""
    walk_minutes: int = 0
    depart_at: datetime | None = None
    remind_at: datetime | None = None
    status: str = "going"


class NotificationOut(BaseModel):
    id: int
    kind: str
    title: str
    body: str
    activity_id: int | None = None
    read_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationListOut(BaseModel):
    unread: int
    items: list[NotificationOut]


class EnrollmentOut(BaseModel):
    id: int
    activity_id: int
    title: str
    organizer: str = ""
    start_at: datetime
    end_at: datetime | None = None
    location_name: str = ""
    status: str
    position: int | None = None
    created_at: datetime


class AdminUserOut(BaseModel):
    id: int
    username: str
    display_name: str
    role: str
    college: str = ""
    grade: str = ""
    disabled: bool = False
    created_at: datetime
    enrollment_count: int = 0
    intent_count: int = 0


class UserUpdateIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=64)
    college: str | None = Field(default=None, max_length=64)
    grade: str | None = Field(default=None, max_length=32)
    role: str | None = Field(default=None, pattern=r"^(student|operator|admin)$")
    disabled: bool | None = None


class ResetPasswordIn(BaseModel):
    password: str = Field(min_length=6, max_length=64)


class RosterEntryOut(BaseModel):
    id: int
    user_id: int
    username: str
    display_name: str
    college: str = ""
    grade: str = ""
    status: str
    position: int | None = None
    created_at: datetime


class RosterOut(BaseModel):
    activity_id: int
    title: str
    capacity: int | None = None
    confirmed: int = 0
    waitlist: int = 0
    items: list[RosterEntryOut] = []


class ManualEnrollIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)


class AuditOut(BaseModel):
    id: int
    actor_name: str
    action: str
    target_type: str
    target_id: str
    detail: str
    created_at: datetime

    model_config = {"from_attributes": True}
