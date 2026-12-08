from dataclasses import asdict, dataclass, field


@dataclass
class Job:
    source: str            # "reddit" | "gmail:linkedin" | "gmail:indeed" | ...
    title: str
    url: str
    text: str = ""
    company: str = ""
    location: str = ""
    posted_at: str = ""    # ISO 8601, quando a fonte informa
    score: int | None = None
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Job":
        campos = cls.__dataclass_fields__
        return cls(**{k: v for k, v in d.items() if k in campos})
