import asyncio
import sys

import pytest


def pytest_asyncio_loop_factories(config, item):
    if sys.platform == "win32":
        return {"selector": asyncio.SelectorEventLoop}
    return None


@pytest.fixture
def local_config(monkeypatch):
    for name in (
        "HR_NOTION_PARENT", "HR_NOTION_TOKEN", "HR_DRIVE_TOKEN", "HR_DRIVE_FOLDER",
        "HR_SALARY_URL", "HR_MODEL", "HR_DATABASE_URL", "HR_REVIEWERS",
        "HR_RETENTION_DAYS", "HR_NICEGUI",
    ):
        monkeypatch.delenv(name, raising=False)
