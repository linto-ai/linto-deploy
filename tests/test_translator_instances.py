"""Translator instances: profile, live values and chart."""

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from linto.backends.k3s import generate_live_values
from linto.model.profile import ProfileConfig

CHART = Path(__file__).resolve().parents[1] / "charts" / "linto-live"
needs_helm = pytest.mark.skipif(shutil.which("helm") is None, reason="helm not installed")


def profile(**fields):
    base = {
        "name": "t",
        "domain": "t.local",
        "backend": "k3s",
        "super_admin_email": "a@t.local",
        "tls_mode": "off",
        "live_session_enabled": True,
        "translator_enabled": True,
    }
    return ProfileConfig(**base | fields)


def test_single_translator_by_default():
    values = generate_live_values(profile())["translator"]
    assert values["instances"] == {}
    assert "replicas" not in values
    assert values["env"]["TRANSLATOR_NAME"] == "gemma"


def test_instances_values():
    instances = {"gemma-a": {"TRANSLATEGEMMA_ENDPOINT": "ws://vllm-a:8000"}, "gemma-b": {}}
    values = generate_live_values(profile(translator_instances=instances))["translator"]
    assert values["instances"] == {name: {"env": env} for name, env in instances.items()}


@pytest.mark.parametrize("name", ["Gemma", "gemma_a", "-gemma", "a" * 53])
def test_instance_name_is_a_short_dns_label(name):
    with pytest.raises(ValidationError, match="DNS label of at most 52 characters"):
        profile(translator_instances={name: {}})


def test_instance_name_of_52_characters_is_accepted():
    assert list(profile(translator_instances={"a" * 52: {}}).translator_instances) == ["a" * 52]


def render(*sets):
    args = ["helm", "template", "t", str(CHART)]
    for s in ("postgres.password=x", "sessionApi.env.SECURITY_CRYPT_KEY=y", "translator.enabled=true", *sets):
        args += ["--set", s]
    return subprocess.run(args, capture_output=True, text=True)


def translators(*sets):
    result = render(*sets)
    assert result.returncode == 0, result.stderr
    docs = [d for d in yaml.safe_load_all(result.stdout) if d and d["kind"] == "Deployment"]
    return {d["metadata"]["name"]: d["spec"] for d in docs if "translator" in d["metadata"]["name"]}


@needs_helm
def test_chart_single_translator():
    deployments = translators()
    assert list(deployments) == ["t-linto-live-translator"]
    spec = deployments["t-linto-live-translator"]
    assert spec["replicas"] == 1
    assert spec["strategy"] == {"type": "Recreate"}
    assert spec["selector"]["matchLabels"]["app.kubernetes.io/component"] == "translator"
    assert "env" not in spec["template"]["spec"]["containers"][0]


@needs_helm
def test_chart_one_deployment_per_instance():
    deployments = translators(
        "translator.instances.gemma-a.env.TRANSLATEGEMMA_ENDPOINT=ws://vllm-a:8000",
        "translator.instances.gemma-a.env.TRANSLATOR_TYPE=gemma",
        "translator.instances.gemma-b.env.TRANSLATEGEMMA_ENDPOINT=ws://vllm-b:8000",
        "translator.instances.gemma-b.env.TRANSLATOR_NAME=ignored",
    )
    assert sorted(deployments) == ["t-linto-live-translator-gemma-a", "t-linto-live-translator-gemma-b"]
    envs = {}
    for name in ("gemma-a", "gemma-b"):
        spec = deployments[f"t-linto-live-translator-{name}"]
        assert spec["replicas"] == 1
        assert spec["strategy"] == {"type": "Recreate"}
        assert spec["selector"]["matchLabels"]["app.kubernetes.io/component"] == f"translator-{name}"
        container = spec["template"]["spec"]["containers"][0]
        assert container["envFrom"] == [{"configMapRef": {"name": "t-linto-live-translator-config"}}]
        envs[name] = {e["name"]: e["value"] for e in container["env"]}
    assert envs == {
        "gemma-a": {
            "TRANSLATOR_NAME": "gemma-a",
            "TRANSLATOR_TYPE": "gemma",
            "TRANSLATEGEMMA_ENDPOINT": "ws://vllm-a:8000",
        },
        "gemma-b": {"TRANSLATOR_NAME": "gemma-b", "TRANSLATEGEMMA_ENDPOINT": "ws://vllm-b:8000"},
    }


@needs_helm
@pytest.mark.parametrize("name", ["Gemma_A", "a" * 53])
def test_chart_rejects_an_instance_name_that_is_not_a_short_dns_label(name):
    result = render(f"translator.instances.{name}.env.X=1")
    assert result.returncode != 0
    assert "is not a DNS label of at most 52 characters" in result.stderr


@needs_helm
def test_chart_accepts_an_instance_name_of_52_characters():
    name = "a" * 52
    spec = translators(f"translator.instances.{name}.env.X=1")[f"t-linto-live-translator-{name}"]
    component = spec["template"]["metadata"]["labels"]["app.kubernetes.io/component"]
    assert component == f"translator-{name}"
    assert len(component) == 63
