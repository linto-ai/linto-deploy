"""Tests for the studio-tasks CronJob values."""

from linto.backends.k3s import generate_studio_values
from linto.model.profile import ProfileConfig


def test_studio_tasks_off_by_default():
    values = generate_studio_values(ProfileConfig(name="test", domain="example.com"))

    assert "studioTasks" not in values


def test_studio_tasks_enabled_with_its_schedule_and_tag():
    profile = ProfileConfig(
        name="test",
        domain="example.com",
        studio_tasks_enabled=True,
        studio_tasks_schedule="*/30 * * * *",
        service_tags={"studio-tasks": "latest-unstable"},
    )

    values = generate_studio_values(profile)

    assert values["studioTasks"] == {
        "enabled": True,
        "schedule": "*/30 * * * *",
        "image": {"tag": "latest-unstable"},
    }


def test_studio_tasks_api_key():
    profile = ProfileConfig(
        name="test",
        domain="example.com",
        studio_tasks_enabled=True,
        studio_tasks_api_key="key",
    )

    assert generate_studio_values(profile)["studioTasks"]["apiKey"] == "key"


def test_studio_tasks_image_override():
    profile = ProfileConfig(
        name="test",
        domain="example.com",
        studio_tasks_enabled=True,
        service_images={"studio-tasks": "registry.example.com/lintoai/studio-tasks:dev-x"},
    )

    values = generate_studio_values(profile)

    assert values["studioTasks"]["image"] == {
        "repository": "registry.example.com/lintoai/studio-tasks",
        "tag": "dev-x",
    }
