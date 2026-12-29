"""Pure demo domain; persistence, tenancy and real outcomes are deferred."""
from enum import StrEnum
from dataclasses import dataclass, replace

class State(StrEnum):
    NEW = "new"
    ASSIGNED = "assigned"
    CONTACTED = "contacted"
    WON = "won"
    LOST = "lost"

TRANSITIONS = {
    State.NEW: {State.ASSIGNED},
    State.ASSIGNED: {State.CONTACTED, State.LOST},
    State.CONTACTED: {State.WON, State.LOST},
    State.WON: set(),
    State.LOST: set(),
}
STAFF = ("Demo staff A", "Demo staff B")

@dataclass(frozen=True)
class Lead:
    id: int
    pack: str
    intake: tuple[tuple[str, str], ...]
    pack_version: int = 1
    state: State = State.NEW
    staff: str | None = None
    callback: str | None = None

    @property
    def pending(self) -> bool:
        return self.state not in (State.WON, State.LOST)

    def transition(self, target: State, staff: str | None = None) -> "Lead":
        if target not in TRANSITIONS[self.state]:
            raise ValueError("Invalid transition")
        if target == State.ASSIGNED:
            if staff not in STAFF:
                raise ValueError("Select a demo staff member")
            return replace(self, state=target, staff=staff, callback="Tomorrow (demo)")
        if staff is not None:
            raise ValueError("Staff may only be supplied on assignment")
        return replace(self, state=target)
