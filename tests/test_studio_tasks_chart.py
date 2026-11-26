"""helm template of the studio-tasks CronJob of the linto-studio chart (skipped without helm)."""

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

CHART = Path(__file__).resolve().parents[1] / "charts" / "linto-studio"
pytestmark = pytest.mark.skipif(shutil.which("helm") is None, reason="helm not installed")


def render(*sets):
    args = ["helm", "template", "t", str(CHART)]
    for s in sets:
        args += ["--set", s]
    result = subprocess.run(args, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return [d for d in yaml.safe_load_all(result.stdout) if d]


def find(docs, kind, name):
    return next((d for d in docs if d["kind"] == kind and d["metadata"]["name"] == name), None)


def tasks_env(docs):
    job = find(docs, "CronJob", "t-linto-studio-tasks")
    container = job["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]
    return {e["name"]: e for e in container["env"]}


def test_off_by_default():
    assert find(render(), "CronJob", "t-linto-studio-tasks") is None


def test_signs_in_with_the_super_administrator_of_the_studio_secret():
    docs = render("studioTasks.enabled=true")

    env = tasks_env(docs)
    assert env["STUDIO_API_URL"]["value"] == "http://t-linto-studio-api:80"
    assert env["SUPER_ADMIN_EMAIL"]["valueFrom"]["secretKeyRef"]["key"] == "admin-email"
    assert env["SUPER_ADMIN_PWD"]["valueFrom"]["secretKeyRef"]["key"] == "admin-password"
    assert "STUDIO_API_KEY" not in env
    assert "tasks-api-key" not in find(docs, "Secret", "t-linto-studio-secrets")["stringData"]


def test_api_key_replaces_the_account():
    docs = render("studioTasks.enabled=true", "studioTasks.apiKey=key")

    env = tasks_env(docs)
    assert env["STUDIO_API_KEY"]["valueFrom"]["secretKeyRef"]["key"] == "tasks-api-key"
    assert "SUPER_ADMIN_EMAIL" not in env and "SUPER_ADMIN_PWD" not in env
    assert find(docs, "Secret", "t-linto-studio-secrets")["stringData"]["tasks-api-key"] == "key"
