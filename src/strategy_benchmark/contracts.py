"""The public task, strategy and scorer contracts."""
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class Task:
    id: str
    prompt: str
    format: str = "text"
    metadata: dict = field(default_factory=dict)


@dataclass
class Answer:
    value: Any
    diagnostics: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Score:
    correct: int
    total: int
    details: dict = field(default_factory=dict)

    def __post_init__(self):
        if not 0 <= self.correct <= self.total or self.total == 0:
            raise ValueError("Score requires 0 <= correct <= total and total > 0")

    @property
    def fraction(self):
        return self.correct / self.total


class Runtime(Protocol):
    def infer(self, model: str, prompt: str, *, temperature: float = 0,
              seed: int | None = None, max_tokens: int = 512,
              system_prompt: str | None = None) -> str | None: ...
    def function(self, code: str, payload=None, *, timeout_seconds: float = 30) -> Any: ...


class Strategy(Protocol):
    def __call__(self, task: Task, runtime: Runtime, options: dict) -> Answer: ...


class Scorer(Protocol):
    def __call__(self, task: Task, expected: Any, answer: Any) -> Score: ...
