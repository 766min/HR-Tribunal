from dataclasses import dataclass, field
import os



def parse_reviewers(spec: str | None) -> dict[str, str]:
    """`name:password,name2:password2`를 {name: password} 형태로 바꿔요. 검토자는 각자 자기 이름으로 결정 기록을 남겨요."""
    reviewers = {}
    for entry in filter(None, (part.strip() for part in (spec or "").split(","))):
        name, separator, password = entry.partition(":")
        if not separator or not name.strip() or not password:
            raise ValueError("HR_REVIEWERS entries must look like name:password")
        if name.strip() in reviewers:
            raise ValueError("Reviewer names must be unique")
        reviewers[name.strip()] = password
    return reviewers


@dataclass(frozen=True)
class Settings:
    database: str | None = field(repr=False)
    demo_db: str
    reviewers: dict[str, str] = field(repr=False)
    model: str | None
    notion_parent: str | None
    notion_token: str | None = field(repr=False)
    drive_token: str | None = field(repr=False)
    drive_folder: str | None
    salary_url: str | None
    nicegui: bool
    retention_days: int

    @property
    def demo(self) -> bool:
        """가상 데이터만 써요. 모델, Notion, Drive는 연결하지 않으며, 키워드로 점수를 매기는 방식은 여기서만 허용해요."""
        return not (self.model or self.notion_parent or self.drive_token)

    @classmethod
    def from_env(cls) -> "Settings":
        read = os.getenv
        database = read("HR_DATABASE_URL")
        if database and not database.startswith(("postgresql://", "postgres://")):
            raise ValueError("HR_DATABASE_URL must be a PostgreSQL connection URL")
        settings = cls(
            database=database, demo_db=read("HR_DEMO_DB", "data/demo.sqlite"),
            reviewers=parse_reviewers(read("HR_REVIEWERS")),
            model=read("HR_MODEL"),
            notion_parent=read("HR_NOTION_PARENT"), notion_token=read("HR_NOTION_TOKEN"),
            drive_token=read("HR_DRIVE_TOKEN"), drive_folder=read("HR_DRIVE_FOLDER"),
            salary_url=read("HR_SALARY_URL"), nicegui=read("HR_NICEGUI") == "1",
            retention_days=int(read("HR_RETENTION_DAYS", "180")),
        )
        if bool(settings.notion_parent) != bool(settings.notion_token):
            raise ValueError("Set both the Notion target page and its access token")
        if settings.drive_token and not settings.drive_folder:
            raise ValueError("Set HR_DRIVE_FOLDER so only files in the screening folder are read")
        if settings.retention_days < 1:
            raise ValueError("HR_RETENTION_DAYS must be at least 1")
        if not settings.demo and not (settings.database and settings.reviewers and settings.model):
            raise ValueError("Real applications require PostgreSQL, HR_REVIEWERS, and HR_MODEL")
        return settings
