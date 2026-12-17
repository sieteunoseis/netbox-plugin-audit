"""Check result types and severity levels."""

import re
from dataclasses import dataclass, field
from enum import Enum

EMAIL = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9-])[A-Za-z0-9.-]*(\.[A-Za-z]{2,})\b")


def mask_emails(text: str) -> str:
    """j.doe@example.com -> j***@e***.com, so reports posted publicly don't expose addresses."""
    return EMAIL.sub(lambda m: f"{m.group(1)}***@{m.group(2)}***{m.group(3)}", text)


class Severity(Enum):
    PASS = "pass"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


@dataclass
class CheckResult:
    name: str
    severity: Severity
    message: str
    category: str = ""

    def __post_init__(self):
        self.message = mask_emails(self.message)


@dataclass
class CategoryResult:
    name: str
    icon: str
    results: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.severity == Severity.PASS)

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def errors(self) -> int:
        return sum(1 for r in self.results if r.severity == Severity.ERROR)

    @property
    def warnings(self) -> int:
        return sum(1 for r in self.results if r.severity == Severity.WARNING)

    @property
    def infos(self) -> int:
        return sum(1 for r in self.results if r.severity == Severity.INFO)
