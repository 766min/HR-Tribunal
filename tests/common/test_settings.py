import pytest

from src.bootstrap import create_app


@pytest.mark.parametrize("env, message", [
    ({"HR_NOTION_PARENT": "test-parent"}, "both the Notion"),
    ({"HR_DRIVE_TOKEN": "test-only"}, "HR_DRIVE_FOLDER"),
    ({"HR_NOTION_PARENT": "test-parent", "HR_NOTION_TOKEN": "test-only"}, "require PostgreSQL"),
    ({"HR_REVIEWERS": "kim"}, "name:password"),
])
def test_config_rejects_incomplete_setup_before_lifespan(monkeypatch, local_config, env, message):
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=message):
        create_app()
