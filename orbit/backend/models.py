"""Pydantic models for the HTTP API and the WebSocket event protocol.

Keeping these in one place means the FastAPI routes, the agent loop and the
frontend's generated types all agree on the wire format.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Shared enums (as Literals so they serialise as plain strings)
# ---------------------------------------------------------------------------
ApprovalMode = Literal["ask", "auto_edits", "full_auto"]
AgentMode = Literal["normal", "plan", "fast"]
SessionStatus = Literal["idle", "running", "waiting", "done", "failed", "stopped", "planning"]
RiskLevel = Literal["safe", "edit", "command", "dangerous"]


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------
class CreateSessionRequest(BaseModel):
    workspace: str
    title: str | None = None
    model: str | None = None
    mode: AgentMode = "normal"
    approval_mode: ApprovalMode = "auto_edits"


class UpdateSessionRequest(BaseModel):
    title: str | None = None
    model: str | None = None
    mode: AgentMode | None = None
    approval_mode: ApprovalMode | None = None
    workspace: str | None = None


class RunRequest(BaseModel):
    goal: str


class FileWriteRequest(BaseModel):
    path: str
    content: str


class FileCreateRequest(BaseModel):
    path: str
    is_dir: bool = False


class FileRenameRequest(BaseModel):
    path: str
    new_path: str


class FileDeleteRequest(BaseModel):
    path: str


class RevertRequest(BaseModel):
    change_id: int | None = None
    session_id: str | None = None


class UpdatePlanRequest(BaseModel):
    tasks: list[dict[str, Any]]


class ArtifactWriteRequest(BaseModel):
    name: str
    content: str


class SettingsPayload(BaseModel):
    temperature: float = 0.2
    num_ctx: int = 8192
    max_steps: int = 25
    system_prompt_extra: str = ""
    disabled_tools: list[str] = Field(default_factory=list)


class ApprovalResponse(BaseModel):
    request_id: str
    decision: Literal["approve", "reject", "approve_always"]
    comment: str | None = None


class PlanDecision(BaseModel):
    decision: Literal["approve", "reject"]
    comment: str | None = None


# ---------------------------------------------------------------------------
# WebSocket: messages sent BY the client
# ---------------------------------------------------------------------------
class ClientMessage(BaseModel):
    type: Literal[
        "run",
        "stop",
        "approval",
        "plan_decision",
        "answer",
        "ping",
        "subscribe",
    ]
    session_id: str | None = None
    goal: str | None = None
    request_id: str | None = None
    decision: str | None = None
    comment: str | None = None
    answer: str | None = None


# ---------------------------------------------------------------------------
# WebSocket: events sent TO the client
# ---------------------------------------------------------------------------
class EventType:
    TOKEN = "token"
    THINKING = "thinking"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    COMMAND_OUTPUT = "command_output"
    APPROVAL_REQUEST = "approval_request"
    APPROVAL_RESULT = "approval_result"
    PLAN_UPDATE = "plan_update"
    PLAN_PROPOSED = "plan_proposed"
    ARTIFACT_UPDATE = "artifact_update"
    FILE_CHANGED = "file_changed"
    CHECKPOINT = "checkpoint"
    QUESTION = "question"
    STATUS = "status"
    STEP = "step"
    USAGE = "usage"
    ERROR = "error"
    DONE = "done"
    SESSION_UPDATE = "session_update"
    TERMINAL_OUTPUT = "terminal_output"
    CONTEXT_INFO = "context_info"
    INFO = "info"


class Event(BaseModel):
    type: str
    session_id: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    ts: str | None = None

    def dump(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------
class ModelInfo(BaseModel):
    name: str
    size: int | None = None
    parameter_size: str | None = None
    quantization: str | None = None
    family: str | None = None
    modified_at: str | None = None


class ModelsResponse(BaseModel):
    online: bool
    models: list[ModelInfo] = Field(default_factory=list)
    default_model: str = ""
    resolved_default: str = ""
    notice: str = ""
    error: str = ""


class SessionOut(BaseModel):
    id: str
    title: str
    workspace: str
    model: str
    mode: str
    approval_mode: str
    status: str
    created_at: str
    updated_at: str
    meta: dict[str, Any] = Field(default_factory=dict)
    current_task: str = ""
    last_action: str = ""


class ChangeOut(BaseModel):
    id: int
    session_id: str
    step: int
    path: str
    kind: str
    added: int
    removed: int
    reverted: int
    created_at: str


class ToolInfo(BaseModel):
    name: str
    description: str
    enabled: bool = True
    schema_: dict[str, Any] = Field(default_factory=dict, alias="schema")

    model_config = {"populate_by_name": True}
