"""Versioned, strictly validated synthetic configuration (no executable rules)."""
from pathlib import Path
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Text = Annotated[str, Field(min_length=1, max_length=160)]

class IntakeField(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    key: Literal["service", "occasion", "session", "membership"]
    label: Text
    options: tuple[Text, ...]

    @model_validator(mode="after")
    def options_unique(self):
        if not self.options or len(set(self.options)) != len(self.options):
            raise ValueError("Options must be nonempty and unique")
        return self

class Pack(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    key: Literal["salon", "gym"]
    version: Literal[1]
    label: Text
    fields: tuple[IntakeField, ...]
    outcome: Text
    preview: Text

    @model_validator(mode="after")
    def expected_fields(self):
        expected = {"salon": {"service", "occasion"}, "gym": {"session", "membership"}}
        if len(self.fields) != 2 or {f.key for f in self.fields} != expected[self.key]:
            raise ValueError("Invalid pack fields")
        return self

    def validate_intake(self, values: dict[str, str]):
        if set(values) != {f.key for f in self.fields}:
            raise ValueError("Required intake fields do not match pack")
        if any(values[f.key] not in f.options for f in self.fields):
            raise ValueError("Select only synthetic options")
        return tuple(sorted(values.items()))

def load_packs() -> dict[str, Pack]:
    root = Path(__file__).parent / "packs"
    packs = [Pack.model_validate_json((root / f"{key}.json").read_text())
             for key in ("salon", "gym")]
    if {p.key for p in packs} != {"salon", "gym"}:
        raise ValueError("Duplicate or missing pack")
    return {p.key: p for p in packs}
