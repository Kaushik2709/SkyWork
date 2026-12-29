"""Local review and dispatch policy for the disposable pointer fixture.

An adapter must make validation and delivery atomic with respect to target
changes and must never block on external work while holding the broker lock.
Adapters can limit which actions their selected surface supports.
"""
from dataclasses import dataclass
from enum import Enum
import re
from threading import Lock
from time import monotonic


class Action(Enum):
    HOVER = "Hover"
    CLICK = "Click"
    DOUBLE_CLICK = "Double-click"
    RIGHT_CLICK = "Right-click"
    MENU_CLICK = "Click menu item"
    MIDDLE_CLICK = "Middle-click"
    DRAG = "Drag"
    SCROLL_LEFT = "Scroll left"
    SCROLL_RIGHT = "Scroll right"
    SCROLL_UP = "Scroll up"
    SCROLL_DOWN = "Scroll down"


class Target(Enum):
    INFO = "Info icon"
    TAB = "Appearance tab"
    WORD = "Example"
    LIST = "Sample list"
    PAD = "Gesture pad"
    CONTEXT = "Inspect sample"


class Event(Enum):
    MOVE = "move"
    DOWN = "left down"
    UP = "left up"
    WHEEL_UP = "wheel up"
    WHEEL_DOWN = "wheel down"
    RIGHT_DOWN = "right down"
    RIGHT_UP = "right up"
    MIDDLE_DOWN = "middle down"
    MIDDLE_UP = "middle up"
    WHEEL_LEFT = "wheel left"
    WHEEL_RIGHT = "wheel right"
    DRAG_MOTION = "drag motion"


class Status(Enum):
    VERIFIED = "Verified"
    LIMIT = "Already at limit"
    CANCELLED = "Cancelled"
    BLOCKED = "Blocked"
    FAILED = "Failed"
    UNKNOWN = "Outcome unknown"


# Input phrases select complete allowlisted operations. No arbitrary target,
# coordinates, modifier, extra steps or scroll amount reach the adapter.
COMMANDS = {
    "hover over the info icon": (Action.HOVER, Target.INFO),
    "move to the info icon": (Action.HOVER, Target.INFO),
    "hover over info icon": (Action.HOVER, Target.INFO),
    "click the appearance tab": (Action.CLICK, Target.TAB),
    "click appearance tab": (Action.CLICK, Target.TAB),
    "double-click the word example": (Action.DOUBLE_CLICK, Target.WORD),
    "double click the word example": (Action.DOUBLE_CLICK, Target.WORD),
    "scroll down a little in this list": (Action.SCROLL_DOWN, Target.LIST),
    "scroll up a little in this list": (Action.SCROLL_UP, Target.LIST),
    "right-click the gesture pad": (Action.RIGHT_CLICK, Target.PAD),
    "click inspect sample": (Action.MENU_CLICK, Target.CONTEXT),
    "middle-click the gesture pad": (Action.MIDDLE_CLICK, Target.PAD),
    "drag the handle to the drop zone": (Action.DRAG, Target.PAD),
    "scroll left a little in this list": (Action.SCROLL_LEFT, Target.LIST),
    "scroll right a little in this list": (Action.SCROLL_RIGHT, Target.LIST),
}
SEQUENCES = {
    Action.HOVER: (Event.MOVE,),
    Action.CLICK: (Event.MOVE, Event.DOWN, Event.UP),
    Action.DOUBLE_CLICK: (Event.MOVE, Event.DOWN, Event.UP, Event.DOWN, Event.UP),
    Action.SCROLL_UP: (Event.MOVE, Event.WHEEL_UP),
    Action.SCROLL_DOWN: (Event.MOVE, Event.WHEEL_DOWN),
    Action.RIGHT_CLICK: (Event.MOVE, Event.RIGHT_DOWN, Event.RIGHT_UP),
    Action.MENU_CLICK: (Event.MOVE, Event.DOWN, Event.UP),
    Action.MIDDLE_CLICK: (Event.MOVE, Event.MIDDLE_DOWN, Event.MIDDLE_UP),
    Action.DRAG: (Event.MOVE, Event.DOWN, Event.DRAG_MOTION, Event.UP),
    Action.SCROLL_LEFT: (Event.MOVE, Event.WHEEL_LEFT),
    Action.SCROLL_RIGHT: (Event.MOVE, Event.WHEEL_RIGHT),
}
EFFECTS = {
    Action.HOVER: "Shows the info tooltip",
    Action.CLICK: "Selects Appearance",
    Action.DOUBLE_CLICK: "Selects Example",
    Action.SCROLL_UP: "Moves the sample list up one step",
    Action.SCROLL_DOWN: "Moves the sample list down one step",
    Action.RIGHT_CLICK: "Shows the pad’s context actions",
    Action.MENU_CLICK: "Runs the sample inspection and closes the context menu",
    Action.MIDDLE_CLICK: "Marks a middle click on the pad",
    Action.DRAG: "Moves the handle to the drop zone in the same window",
    Action.SCROLL_LEFT: "Moves the sample list left one step",
    Action.SCROLL_RIGHT: "Moves the sample list right one step",
}
BASIC_ACTIONS = frozenset((Action.HOVER, Action.CLICK, Action.DOUBLE_CLICK,
                           Action.SCROLL_UP, Action.SCROLL_DOWN))
PRESS = frozenset((Event.DOWN, Event.RIGHT_DOWN, Event.MIDDLE_DOWN))
RELEASE = frozenset((Event.UP, Event.RIGHT_UP, Event.MIDDLE_UP))
LEASE_SECONDS = 60
REVIEW_SECONDS = 10
FRESH_SECONDS = 0.25


def parse(text):
    if not isinstance(text, str) or len(text) > 96 or not text.isascii():
        return None
    command = re.sub(r"\s+", " ", text.strip().lower()).removesuffix(".")
    command = re.sub(r"^(right|middle) click ", r"\1-click ", command)
    return COMMANDS.get(command)


@dataclass(frozen=True)
class Scope:
    app_instance: str
    window: str


@dataclass(frozen=True)
class Observation:
    scope: Scope
    geometry: int
    frame: int
    captured: float
    target: Target
    ready: bool
    reached: bool = False
    at_limit: bool = False


@dataclass(frozen=True)
class Grant:
    scope: Scope
    generation: int
    actions: frozenset[Action]
    expires: float


@dataclass(frozen=True)
class Proposal:
    id: int
    generation: int
    observation: Observation
    action: Action
    expires: float


@dataclass(frozen=True)
class Approval:
    proposal: Proposal
    expires: float


@dataclass(frozen=True)
class Receipt:
    id: int
    status: Status
    reason: str
    attempts: int
    delivered: int
    elapsed_ms: float


@dataclass
class Execution:
    approval: Approval
    started: float
    attempts: int = 0
    delivered: int = 0
    held: bool = False
    next_at: float = 0
    next_by: float = float("inf")


class Broker:
    """The UI alone enables, proposes and approves. Each step emits at most one event."""

    def __init__(self, adapter, clock=monotonic):
        self.adapter = adapter
        self.clock = clock
        self.lock = Lock()
        self.grant = self.pending = self.execution = None
        self.serial = 0

    def enable(self, scope):
        with self.lock:
            self._disarm("Replaced grant")
            if scope != self.adapter.scope:
                return False
            self.serial += 1
            actions = getattr(self.adapter, "actions", BASIC_ACTIONS)
            self.grant = Grant(scope, self.serial, actions, self.clock() + LEASE_SECONDS)
            return True

    def propose(self, text):
        with self.lock:
            self.pending = None
            command = parse(text)
            now = self.clock()
            if not command or self.execution or not self.grant or now >= self.grant.expires:
                return None
            action, target = command
            if action not in self.grant.actions:
                return None
            try:
                observation = self.adapter.observe(target, action)
            except (OSError, RuntimeError):
                self._disarm("Fixture adapter unavailable")
                return None
            now = self.clock()
            if now >= self.grant.expires or not self._valid(observation, target, now):
                return None
            self.serial += 1
            self.pending = Proposal(self.serial, self.grant.generation, observation, action,
                                    min(now + REVIEW_SECONDS, self.grant.expires))
            return self.pending

    def approve(self, proposal):
        with self.lock:
            now = self.clock()
            if proposal is None or proposal is not self.pending:
                return False
            self.pending = None
            if not self.grant or proposal.generation != self.grant.generation or now >= proposal.expires:
                return False
            self.execution = Execution(Approval(proposal, proposal.expires), now)
            return True

    def dismiss(self):
        with self.lock:
            self.pending = None

    def disarm(self, reason="Stopped"):
        with self.lock:
            return self._disarm(reason)

    def _disarm(self, reason):
        self.pending = self.grant = None
        if self.execution:
            return self._finish(Status.CANCELLED, reason, revoke=True)

    def _finish(self, status, reason="", revoke=False):
        job, self.execution = self.execution, None
        if revoke:
            self.pending = self.grant = None
        if job.held:
            try:
                self.adapter.release_owned()
            except (OSError, RuntimeError):
                self.grant = None
                status, reason = Status.UNKNOWN, "Fixture cleanup failed"
        if job.delivered and status in (Status.BLOCKED, Status.CANCELLED, Status.FAILED):
            status = Status.UNKNOWN
        return Receipt(job.approval.proposal.id, status, reason, job.attempts, job.delivered,
                       (self.clock() - job.started) * 1000)

    def _valid(self, state, target, now):
        return (self.grant is not None and state.scope == self.grant.scope and state.ready
                and state.target is target and 0 <= now - state.captured <= FRESH_SECONDS)

    def step(self):
        with self.lock:
            job = self.execution
            if job is None:
                return None
            now = self.clock()
            if not self.grant or now >= job.approval.expires:
                return self._finish(Status.CANCELLED, "Approval or lease expired", revoke=True)
            if now < job.next_at:
                return None
            proposal = job.approval.proposal
            original = proposal.observation
            target = original.target
            sequence = SEQUENCES[proposal.action]
            try:
                state = self.adapter.observe(target, proposal.action)
                now = self.clock()
                if now >= job.approval.expires or now >= job.next_by:
                    return self._finish(Status.CANCELLED, "Dispatch deadline expired", revoke=True)
                if (not self._valid(state, target, now) or state.geometry != original.geometry
                        or state.frame <= original.frame):
                    return self._finish(Status.BLOCKED, "Fixture scope or target changed", revoke=True)
                if job.delivered == len(sequence):
                    if state.reached:
                        return self._finish(Status.VERIFIED)
                    return self._finish(Status.UNKNOWN, "Expected state was not observed", revoke=True)
                if job.delivered == 0:
                    if state.at_limit:
                        return self._finish(Status.LIMIT)
                    if state.reached and proposal.action is Action.CLICK:
                        return self._finish(Status.VERIFIED, "Already selected")
                event = sequence[job.delivered]
                job.attempts += 1
                # Claim a potentially delivered press before handing it off.
                if event in PRESS:
                    job.held = True
                if not self.adapter.deliver(state, event, proposal.action):
                    return self._finish(Status.BLOCKED, "Fixture rejected delivery", revoke=True)
                job.delivered += 1
                if event in RELEASE:
                    job.held = False
                if proposal.action is Action.DOUBLE_CLICK:
                    if job.delivered == 3:
                        job.next_at = now + self.adapter.double_click_delay
                        job.next_by = now + self.adapter.double_click_limit
                    elif job.delivered == 5:
                        job.next_by = float("inf")
            except (OSError, RuntimeError):
                status = Status.UNKNOWN if job.attempts else Status.FAILED
                return self._finish(status, "Fixture adapter failed", revoke=True)
            return None
