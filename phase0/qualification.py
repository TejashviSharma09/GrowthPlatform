"""Discovery scoring; unknown dimensions must remain unknown."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Qualification:
    scores: tuple[int | None, ...]
    permission_verified: bool = False
    owner_verified: bool = False

    def __post_init__(self):
        if len(self.scores) != 5 or any(
            x is not None and (type(x) is not int or x not in (0, 1, 2))
            for x in self.scores
        ):
            raise ValueError("Five scores required: 0, 1, 2, or None")

    @property
    def total(self) -> int | None:
        return None if None in self.scores else sum(self.scores)

    @property
    def priority(self) -> bool:
        return (
            self.total is not None and self.total >= 8
            and self.scores[2] > 0 and self.scores[3] > 0
        )

    @property
    def live_gate(self) -> bool:
        """Only an evidence gate, not authorization to deploy."""
        return self.priority and self.permission_verified and self.owner_verified
