"""Independent local report boards, legacy section migration, schedules and targets."""
from dataclasses import dataclass, field
from datetime import date, datetime, time
import re
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator, model_validator
from osbi_contracts.models import StrictModel
from .push_wecom_webhook import MESSAGE_TYPES, parse_mentions, validate_webhook_url

DEFAULT_TIMEZONE = "Asia/Shanghai"
DEFAULT_DOCX_FILENAME = "基层工作动态回顾与热点展望"
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
SELECTORS = ("candidates", "action", "policy", "evidence")
TARGET_TYPES = ("wechat-linux-container", "awada", "wecom-webhook")


class ReportQuery(StrictModel):
    text: str = Field(default="", max_length=1000)
    entityUris: list[str] = Field(default_factory=list, max_length=500)
    contentTypes: list[str] = Field(default_factory=list, max_length=20)
    territoryPreference: list[str] = Field(default_factory=list, max_length=20)
    territoryMode: Literal["prefer", "only"] = "prefer"
    sourceScope: Literal["inherit", "all", "own"] = "inherit"


class ReportLocalRules(StrictModel):
    keywords: list[str] = Field(default_factory=list, max_length=50)
    excludeKeywords: list[str] = Field(default_factory=list, max_length=50)
    leaderBoost: bool = True
    localityPenalty: bool = True
    jev: Literal["inherit", "on", "off"] = "inherit"


class ReportTopicRules(StrictModel):
    """Optional task-local article admission; no customer vocabulary is shipped."""
    focusKeywords: list[str] = Field(default_factory=list, max_length=50)
    focusMatch: Literal["any", "all"] = "any"
    inheritSectionKeywords: bool = False
    focusContexts: list[str] = Field(default_factory=list, max_length=50)
    practiceKeywords: list[str] = Field(default_factory=list, max_length=50)
    noiseKeywords: list[str] = Field(default_factory=list, max_length=50)
    noiseScope: Literal["title", "all"] = "title"

    @field_validator("focusKeywords", "focusContexts", "practiceKeywords", "noiseKeywords")
    @classmethod
    def clean_terms(cls, values):
        import unicodedata
        cleaned, seen = [], set()
        for value in values:
            value = unicodedata.normalize("NFKC", value).strip()
            if not value or len(value) > 120:
                raise ValueError("Topic terms must contain 1-120 characters")
            if value.casefold() not in seen:
                cleaned.append(value)
                seen.add(value.casefold())
        return cleaned

    @property
    def active(self):
        return bool(self.focusKeywords or self.focusContexts or
                    self.practiceKeywords or self.noiseKeywords)


class ReportSection(StrictModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")
    title: str = Field(min_length=1, max_length=120)
    channels: list[str] = Field(min_length=1, max_length=8)
    query: ReportQuery = Field(default_factory=ReportQuery)
    localRules: ReportLocalRules = Field(default_factory=ReportLocalRules)

    @field_validator("channels")
    @classmethod
    def clean_channels(cls, value):
        cleaned = [channel.strip() for channel in value]
        if any(not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", channel) for channel in cleaned):
            raise ValueError("Channel IDs must use lowercase letters, digits, '-' or '_'")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Section channels must be unique")
        return cleaned


class ReportBoardOverride(StrictModel):
    """Legacy input accepted when a profile supplies the referenced section."""
    section: str = Field(min_length=1, max_length=120)
    selector: Literal["candidates", "action", "policy", "evidence"] = "candidates"
    topN: int = Field(default=3, ge=1, le=20)
    minEdges: int = Field(default=4, ge=1, le=100)
    purpose: str = Field(default="", max_length=4000)
    prompt: str = Field(default="", max_length=8000)
    sourceScope: Literal["inherit", "all", "own"] = "inherit"
    topicRules: ReportTopicRules = Field(default_factory=ReportTopicRules)
    format: Literal["four-part", "prose"] = "four-part"
    excludeZeroRelation: bool = True


class ReportBoard(ReportSection):
    """One task's complete retrieval and editorial settings."""
    selector: Literal["candidates", "action", "policy", "evidence"] = "candidates"
    topN: int = Field(default=3, ge=1, le=20)
    minEdges: int = Field(default=4, ge=1, le=100)
    purpose: str = Field(default="", max_length=4000)
    prompt: str = Field(default="", max_length=8000)
    sourceScope: Literal["inherit", "all", "own"] = "inherit"
    topicRules: ReportTopicRules = Field(default_factory=ReportTopicRules)
    format: Literal["four-part", "prose"] = "four-part"
    excludeZeroRelation: bool = True


class ReportSchedule(StrictModel):
    time: str = "08:40"
    weekday: Literal["monday", "tuesday", "wednesday", "thursday", "friday",
                     "saturday", "sunday"] | None = None
    timezone: str = DEFAULT_TIMEZONE

    @field_validator("time")
    @classmethod
    def valid_clock(cls, value):
        if len(value) != 5:
            raise ValueError("Schedule time must use HH:MM")
        try:
            time.fromisoformat(value)
        except ValueError as error:
            raise ValueError("Schedule time must use HH:MM") from error
        return value

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value):
        try:
            ZoneInfo(value)
        except Exception as error:
            raise ValueError("Unknown schedule timezone") from error
        return value


class ReportTask(StrictModel):
    enabled: bool = False
    schedule: ReportSchedule
    boards: list[ReportBoard | ReportBoardOverride] = Field(default_factory=list, max_length=20)
    targetIds: list[str] = Field(default_factory=list, max_length=20)
    dryRun: bool = True
    # Weeklyreport only: deliver the generated docx alongside the text digest.
    # wechat-linux-container reports file_not_supported through the same target
    # interface, so callers never special-case target types.
    sendFile: bool = True
    docxFilename: str = Field(default=DEFAULT_DOCX_FILENAME, min_length=1, max_length=120)
    prompt: str = Field(default="", max_length=12000)

    @field_validator("docxFilename")
    @classmethod
    def valid_docx_filename(cls, value):
        """Accept a portable base name; the generator owns the date and suffix."""
        value = value.strip()
        if value.lower().endswith(".docx"):
            value = value[:-5].rstrip()
        # Upgrade the former built-in name while preserving custom names.
        if value == DEFAULT_DOCX_FILENAME + "_图谱版":
            value = DEFAULT_DOCX_FILENAME
        if (not value or value in {".", ".."} or value.endswith(".") or len(value.encode("utf-8")) > 240
                or re.search(r'[<>:"/\\|?*\x00-\x1f\x7f]', value)):
            raise ValueError("DOCX filename must be a nonempty file base name without paths or reserved characters")
        return value

    @model_validator(mode="after")
    def unique_boards(self):
        keys = [board.id if isinstance(board, ReportBoard) else board.section for board in self.boards]
        if len(set(keys)) != len(keys):
            raise ValueError("Board IDs must be unique within each task")
        titles = [board.title for board in self.boards if isinstance(board, ReportBoard)]
        if len(set(titles)) != len(titles):
            raise ValueError("Board titles must be unique within each task")
        if self.enabled and not self.boards:
            raise ValueError("An enabled report task requires at least one section")
        return self


class ReportTarget(StrictModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")
    type: Literal["wechat-linux-container", "awada", "wecom-webhook"]
    label: str = Field(default="", max_length=120)
    enabled: bool = True
    config: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_config(self):
        if self.type == "wecom-webhook":
            allowed = {"webhookUrl", "webhook_url", "webhookConfigured", "mentioned", "msgType"}
            unknown = set(self.config) - allowed
            if unknown:
                raise ValueError(f"Unknown WeCom target fields: {sorted(unknown)}")
            config = dict(self.config)
            webhook = config.pop("webhook_url", "")
            config["webhookUrl"] = validate_webhook_url(config.get("webhookUrl") or webhook or "")
            config.pop("webhookConfigured", None)
            config["msgType"] = config.get("msgType") or "text"
            if config["msgType"] not in MESSAGE_TYPES:
                raise ValueError("WeCom msgType must be text or markdown")
            config["mentioned"] = ", ".join(parse_mentions(config.get("mentioned")))
            self.config = config
            return self
        if self.type == "wechat-linux-container":
            allowed = {"baseUrl", "base_url", "window", "token", "configPath", "config_path",
                       "tokenConfigured", "tokenSuffix"}
        else:
            allowed = {"configPath", "config_path", "channelId", "channel_id", "fileChannelId", "file_channel_id"}
        unknown = set(self.config) - allowed
        if unknown:
            raise ValueError(f"Unknown {self.type} target fields: {sorted(unknown)}")
        return self

    def public_config(self) -> dict:
        config = dict(self.config)
        token = config.pop("token", None)
        webhook = config.pop("webhookUrl", None)
        webhook_alias = config.pop("webhook_url", None)
        if self.type == "wechat-linux-container":
            config["tokenConfigured"] = bool(token)
            config["tokenSuffix"] = token[-4:] if token else ""
        elif self.type == "wecom-webhook":
            config["webhookConfigured"] = bool(webhook or webhook_alias)
        return dict(id=self.id, type=self.type, label=self.label, enabled=self.enabled,
                    config=config)


class ReportProfile(StrictModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")
    name: str = Field(min_length=1, max_length=120)
    # Retain legacy templates, including unused ones, without live board links.
    sections: list[ReportSection] = Field(default_factory=list, max_length=20)
    targets: list[ReportTarget] = Field(default_factory=list, max_length=10)
    topnews: ReportTask
    weeklyreport: ReportTask

    @model_validator(mode="before")
    @classmethod
    def expand_legacy_sections(cls, value):
        """Materialize legacy overlays and give each task its own nested objects."""
        if not isinstance(value, dict):
            return value
        data = dict(value)
        raw_sections = data.get("sections", [])
        if not isinstance(raw_sections, list):
            return data
        sections = {}
        for raw in raw_sections:
            section = ReportSection.model_validate(raw)
            sections[section.id] = section
        for task_name in ("topnews", "weeklyreport"):
            raw_task = data.get(task_name)
            if isinstance(raw_task, ReportTask):
                task = raw_task.model_dump()
            elif isinstance(raw_task, dict):
                task = dict(raw_task)
            else:
                continue
            raw_boards = task.get("boards", [])
            if not isinstance(raw_boards, list):
                continue
            boards = []
            for raw_board in raw_boards:
                raw = raw_board.model_dump() if isinstance(raw_board, StrictModel) else raw_board
                if isinstance(raw, dict) and "section" in raw:
                    overlay = ReportBoardOverride.model_validate(raw)
                    section = sections.get(overlay.section)
                    if section is None:
                        raise ValueError(f"{task_name} references unknown section: {overlay.section}")
                    # model_dump creates separate nested query/rule containers.
                    raw = {**section.model_dump(), **overlay.model_dump(exclude={"section"})}
                boards.append(raw)
            task["boards"] = boards
            data[task_name] = task
        return data

    @model_validator(mode="after")
    def validate_profile(self):
        section_ids = {section.id for section in self.sections}
        if len(section_ids) != len(self.sections):
            raise ValueError("Section IDs must be unique")
        if len({section.title for section in self.sections}) != len(self.sections):
            raise ValueError("Section titles must be unique")
        for task_name in ("topnews", "weeklyreport"):
            task = getattr(self, task_name)
            if any(not isinstance(board, ReportBoard) for board in task.boards):
                raise ValueError(f"{task_name} requires complete board settings")
            unknown_targets = [target for target in task.targetIds
                               if target not in {t.id for t in self.targets}]
            if unknown_targets:
                raise ValueError(f"{task_name} references unknown targets: {unknown_targets}")
        if len({target.id for target in self.targets}) != len(self.targets):
            raise ValueError("Target IDs must be unique")
        return self

    def section(self, key: str) -> ReportSection:
        for section in self.sections:
            if section.id == key or section.title == key:
                return section
        raise ValueError(f"Unknown report section: {key}")


@dataclass(frozen=True)
class BoardView:
    """Read-only task board with its effective source scope."""
    id: str
    title: str
    channels: tuple[str, ...]
    query: ReportQuery
    localRules: ReportLocalRules
    selector: str
    topN: int
    minEdges: int
    purpose: str
    prompt: str
    sourceScope: str
    task: str
    profile: str
    topicRules: ReportTopicRules = field(default_factory=ReportTopicRules)
    format: str = "four-part"
    excludeZeroRelation: bool = True

    @property
    def intent(self) -> str:
        return "\n".join(value for value in (self.purpose, self.title) if value)

    @property
    def query_text(self) -> str:
        return self.query.text


def default_report_profiles() -> list[ReportProfile]:
    """Provide an empty workspace; users add boards before enabling tasks."""
    return [ReportProfile(
        id="default", name="Default",
        topnews=ReportTask(schedule=ReportSchedule(time="08:40")),
        weeklyreport=ReportTask(schedule=ReportSchedule(time="07:50", weekday="monday")),
    )]


def _source_scope(default_scope, board):
    if board.sourceScope != "inherit":
        return board.sourceScope
    if board.query.sourceScope != "inherit":
        return board.query.sourceScope
    return default_scope


def _board_view(config, profile, task, board):
    return BoardView(
        id=board.id, title=board.title, channels=tuple(board.channels),
        query=board.query, localRules=board.localRules,
        selector=board.selector, topN=board.topN, minEdges=board.minEdges,
        purpose=board.purpose, prompt=board.prompt,
        sourceScope=_source_scope(config.queryDefaults.sourceScope, board),
        task=task, profile=profile.id, topicRules=board.topicRules,
        format=board.format, excludeZeroRelation=board.excludeZeroRelation)


def board_views(config, profile_id: str, task: str) -> list[BoardView]:
    profile = next((p for p in config.reportProfiles if p.id == profile_id), None)
    if profile is None:
        raise ValueError("Report profile not configured on this client")
    return [_board_view(config, profile, task, board) for board in getattr(profile, task).boards]


def resolve_board(config, profile_id, task, board_id, channel):
    """Resolve a task-local board by stable ID or title and validate its channel."""
    profile = next((p for p in config.reportProfiles if p.id == profile_id), None)
    if profile is None:
        raise ValueError("Report profile not configured on this client")
    task_config = getattr(profile, task)
    board = next((b for b in task_config.boards if b.id == board_id), None)
    if board is None:
        board = next((b for b in task_config.boards if b.title == board_id), None)
    if board is None:
        raise ValueError("Board is not configured for this task")
    if channel not in board.channels:
        raise ValueError("Board is not configured for this channel")
    return profile, _board_view(config, profile, task, board), board.purpose or board.title


def next_run_at(schedule: ReportSchedule, *, now: datetime | None = None) -> float:
    """Timestamp of the next scheduled occurrence after ``now``."""
    zone = ZoneInfo(schedule.timezone)
    current = (now or datetime.now(zone)).astimezone(zone)
    from datetime import timedelta
    hour, minute = map(int, schedule.time.split(":"))
    target = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if schedule.weekday:
        index = WEEKDAYS.index(schedule.weekday)
        ahead = (index - target.weekday()) % 7
        if ahead == 0 and target <= current:
            ahead = 7
        target += timedelta(days=ahead)
    elif target <= current:
        target += timedelta(days=1)
    return target.timestamp()
