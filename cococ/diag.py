"""Diagnostics shared by elaboration, checking and the SMT cross-check."""
from __future__ import annotations

from dataclasses import dataclass, field

# Diagnostic codes that report *incompleteness* (something the source does not
# provide: an appeal, a quorum, a deadline, a clause).  A spec may record such
# a gap with `waive CODE [for SUBJECT] "reason"`; it is then reported as
# "waived" and listed as a known gap in the generated documents.
# Contradictions (I1 partition, I2 coverage, I3 monotonicity, I6 escalation
# and answerability cycles, I8 infeasible deadlines, I10 ladder order, I14 a
# neutral factor that changes the response) can never be waived.
WAIVABLE = {"I4", "I5", "I7", "I9", "I11", "I12", "I13", "I15",
            "G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9"}


@dataclass
class Diagnostic:
    code: str            # e.g. "I3" (invariant), "G2" (gold-standard lint), "E" (elaboration)
    level: str           # "error" | "warning" | "info" | "waived"
    message: str
    line: int | None = None
    related: list[int] = field(default_factory=list)   # other spec lines involved
    witness: dict | None = None                        # counterexample / certificate data
    subject: str | None = None                         # model id the diagnostic is about (for waivers)
    waiver: str | None = None                          # reason, when waived

    def render(self, path: str = "<spec>") -> str:
        loc = f"{path}:{self.line}" if self.line else path
        s = f"{loc}: {self.level} [{self.code}] {self.message}"
        if self.waiver:
            s += f"\n    waived: {self.waiver}"
        if self.related:
            s += f"\n    involved lines: {', '.join(str(l) for l in sorted(set(self.related)))}"
        return s

    def to_json(self) -> dict:
        return {
            "code": self.code, "level": self.level, "message": self.message,
            "line": self.line, "related": self.related, "witness": self.witness,
            "subject": self.subject, "waiver": self.waiver,
        }


def has_errors(diags: list[Diagnostic]) -> bool:
    return any(d.level == "error" for d in diags)
