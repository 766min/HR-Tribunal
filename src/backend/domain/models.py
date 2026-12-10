from dataclasses import dataclass


@dataclass(frozen=True)
class Evidence:
    page: int
    quote: str

    @property
    def key(self) -> str:
        return f"p{self.page}:{self.quote}"


@dataclass(frozen=True)
class Review:
    criterion: str
    score: int
    evidence: str
    rationale: str = ""
    prompt_version: str = ""
