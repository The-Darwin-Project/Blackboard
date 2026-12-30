# tests/test_helm_trusted_ca_bundle.py
# @ai-rules:
# 1. [Constraint]: Render-only Helm contract probes for the OpenShift trusted CA bundle (VMER-2398).
# 2. [Pattern]: Uses subprocess.run('helm template') from the repo root and parses YAML docs (same as test_helm_jenkins_mounts.py).
# 3. [Contract]: trustedCaBundle.enabled=false (default) renders NO CA volume/mount/env; enabled=true mounts the
#    ConfigMap on the brain container (and skill-reconciler when enabled) and the volume is NEVER `optional`.
# 4. [Gotcha]: skill-reconciler only renders with skillReconciler.enabled=true; assert by container name, not order.
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).parent.parent
CA_PATH = "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem"
VOLUME = "trusted-ca-bundle"
SQUAD_ROLES = ("architect", "developer", "sysadmin", "qe")
EVENTLISTENER_BASE_ARGS = (
    "--set", "ephemeralAgents.enabled=true",
    "--set", "gitlab.enabled=true",
    "--set", "gitlab.existingSecret=gl",
)


def _render_helm(*extra_args: str, chart_dir: Path | None = None) -> subprocess.CompletedProcess[str]:
    chart = str(chart_dir) if chart_dir is not None else "./helm"
    return subprocess.run(
        ["helm", "template", "darwin", chart, *extra_args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def _isolated_eventlistener_chart(tmp_path: Path, *, strip_ephemeral: bool = False) -> Path:
    """Copy minimal chart files excluding deployment.yaml so fail-fast guards are tested on tekton-eventlistener.yaml."""
    chart_dir = tmp_path / "helm"
    tpl_dir = chart_dir / "templates"
    tpl_dir.mkdir(parents=True, exist_ok=True)
    src = REPO_ROOT / "helm"
    shutil.copy2(src / "Chart.yaml", chart_dir / "Chart.yaml")
    shutil.copy2(src / "values.yaml", chart_dir / "values.yaml")
    shutil.copy2(src / "templates" / "_helpers.tpl", tpl_dir / "_helpers.tpl")
    el_src = (src / "templates" / "tekton-eventlistener.yaml").read_text(encoding="utf-8")
    if strip_ephemeral:
        eph_marker = "---\napiVersion: triggers.tekton.dev/v1beta1\nkind: TriggerTemplate\nmetadata:\n  name: {{ .Release.Name }}-ephemeral-agent"
        squad_marker = "---\napiVersion: triggers.tekton.dev/v1beta1\nkind: TriggerTemplate\nmetadata:\n  name: {{ .Release.Name }}-squad-agent"
        start = el_src.index(eph_marker)
        end = el_src.index(squad_marker, start)
        el_src = el_src[:start] + el_src[end:]
    (tpl_dir / "tekton-eventlistener.yaml").write_text(el_src, encoding="utf-8")
    return chart_dir


def _brain_pod_spec(*extra_args: str) -> dict:
    result = _render_helm(*extra_args)
    assert result.returncode == 0, result.stderr
    for doc in yaml.safe_load_all(result.stdout):
        if isinstance(doc, dict) and doc.get("kind") == "Deployment" and doc["metadata"]["name"] == "darwin-brain":
            return doc["spec"]["template"]["spec"]
    raise AssertionError("darwin-brain Deployment not rendered")


def _trigger_template_task_spec(name: str, *extra_args: str) -> dict:
    result = _render_helm(*EVENTLISTENER_BASE_ARGS, *extra_args)
    assert result.returncode == 0, result.stderr
    for doc in yaml.safe_load_all(result.stdout):
        if isinstance(doc, dict) and doc.get("kind") == "TriggerTemplate" and doc["metadata"]["name"] == name:
            return doc["spec"]["resourcetemplates"][0]["spec"]["taskSpec"]
    raise AssertionError(f"TriggerTemplate {name!r} not rendered")


def _by_name(items: list[dict], name: str) -> dict:
    return next(item for item in items if item["name"] == name)


def _container(spec: dict, name: str) -> dict:
    return next(c for c in spec["containers"] if c["name"] == name)


def _env(container: dict) -> dict[str, str]:
    return {e["name"]: e.get("value") for e in container.get("env") or [] if e.get("name")}


def _ca_mounts(container: dict) -> list[dict]:
    return [m for m in container.get("volumeMounts") or [] if m.get("name") == VOLUME]


def _ca_volumes(spec: dict) -> list[dict]:
    return [v for v in spec.get("volumes") or [] if v.get("name") == VOLUME]


class TestTrustedCaBundleDisabled:
    @pytest.mark.parametrize("extra", [(), ("--set", "trustedCaBundle.enabled=false")])
    def test_default_render_has_no_ca_wiring(self, extra):
        spec = _brain_pod_spec(*extra)
        assert _ca_volumes(spec) == []
        for container in spec["containers"]:
            assert _ca_mounts(container) == []
            env = _env(container)
            assert env.get("SSL_CERT_FILE") != CA_PATH
            assert env.get("REQUESTS_CA_BUNDLE") != CA_PATH


class TestTrustedCaBundleEnabled:
    def test_brain_container_mounts_ca_bundle_and_exports_env(self):
        spec = _brain_pod_spec("--set", "trustedCaBundle.enabled=true")
        brain = _container(spec, "brain")
        assert _ca_mounts(brain) == [
            {"name": VOLUME, "mountPath": CA_PATH, "subPath": "ca-bundle.crt", "readOnly": True}
        ]
        env = _env(brain)
        assert env["SSL_CERT_FILE"] == CA_PATH
        assert env["REQUESTS_CA_BUNDLE"] == CA_PATH

    def test_configmap_volume_is_not_optional(self):
        """optional: true would mount an empty dir and leave SSL_CERT_FILE dangling; must fail fast instead."""
        spec = _brain_pod_spec("--set", "trustedCaBundle.enabled=true")
        volumes = _ca_volumes(spec)
        assert len(volumes) == 1
        assert volumes[0]["configMap"]["name"] == "config-trusted-cabundle"
        assert "optional" not in volumes[0]["configMap"]

    def test_custom_configmap_name_is_honoured(self):
        spec = _brain_pod_spec(
            "--set", "trustedCaBundle.enabled=true",
            "--set", "trustedCaBundle.configMapName=corp-ca",
        )
        assert _ca_volumes(spec)[0]["configMap"]["name"] == "corp-ca"

    def test_skill_reconciler_also_mounts_when_enabled(self):
        spec = _brain_pod_spec(
            "--set", "trustedCaBundle.enabled=true",
            "--set", "skillReconciler.enabled=true",
        )
        reconciler = _container(spec, "skill-reconciler")
        assert len(_ca_mounts(reconciler)) == 1
        assert _env(reconciler)["SSL_CERT_FILE"] == CA_PATH
        assert len(_ca_volumes(spec)) == 1


class TestTektonEventListenerTrustedCaBundle:
    """Step 1 (T-1): ephemeral-agent and squad-agent TriggerTemplates wire trustedCaBundle and TLS env."""

    def test_ephemeral_agent_mounts_ca_bundle_and_exports_tls_env(self):
        task_spec = _trigger_template_task_spec(
            "darwin-ephemeral-agent", "--set", "trustedCaBundle.enabled=true"
        )
        volumes = _ca_volumes(task_spec)
        assert len(volumes) == 1
        assert volumes[0]["configMap"]["name"] == "config-trusted-cabundle"
        assert "optional" not in volumes[0]["configMap"]

        agent = _by_name(task_spec["steps"], "agent")
        assert _ca_mounts(agent) == [
            {"name": VOLUME, "mountPath": CA_PATH, "subPath": "ca-bundle.crt", "readOnly": True}
        ]
        env = _env(agent)
        assert env["SSL_CERT_FILE"] == CA_PATH
        assert env["REQUESTS_CA_BUNDLE"] == CA_PATH
        assert env["NODE_EXTRA_CA_CERTS"] == CA_PATH

    def test_squad_agent_roles_mount_ca_bundle_and_keeper_excluded(self):
        task_spec = _trigger_template_task_spec(
            "darwin-squad-agent", "--set", "trustedCaBundle.enabled=true"
        )
        volumes = _ca_volumes(task_spec)
        assert len(volumes) == 1
        assert volumes[0]["configMap"]["name"] == "config-trusted-cabundle"
        assert "optional" not in volumes[0]["configMap"]

        for role in SQUAD_ROLES:
            sidecar = _by_name(task_spec["sidecars"], role)
            assert _ca_mounts(sidecar) == [
                {"name": VOLUME, "mountPath": CA_PATH, "subPath": "ca-bundle.crt", "readOnly": True}
            ], f"squad role {role!r} missing trusted-ca-bundle mount"
            env = _env(sidecar)
            assert env.get("SSL_CERT_FILE") == CA_PATH, f"squad role {role!r} missing SSL_CERT_FILE"
            assert env.get("REQUESTS_CA_BUNDLE") == CA_PATH, f"squad role {role!r} missing REQUESTS_CA_BUNDLE"
            assert env.get("NODE_EXTRA_CA_CERTS") == CA_PATH, f"squad role {role!r} missing NODE_EXTRA_CA_CERTS"

        keeper = _by_name(task_spec["steps"], "squad-keeper")
        assert _ca_mounts(keeper) == []
        keeper_env = _env(keeper)
        assert "SSL_CERT_FILE" not in keeper_env
        assert "REQUESTS_CA_BUNDLE" not in keeper_env
        assert "NODE_EXTRA_CA_CERTS" not in keeper_env

    @pytest.mark.parametrize("extra", [(), ("--set", "trustedCaBundle.enabled=false")])
    def test_disabled_omits_ca_bundle_on_both_trigger_templates(self, extra):
        for name, container_keys in (
            ("darwin-ephemeral-agent", ("steps",)),
            ("darwin-squad-agent", ("sidecars", "steps")),
        ):
            task_spec = _trigger_template_task_spec(name, *extra)
            assert _ca_volumes(task_spec) == []
            for key in container_keys:
                for container in task_spec[key]:
                    assert _ca_mounts(container) == []
                    env = _env(container)
                    assert "SSL_CERT_FILE" not in env
                    assert "REQUESTS_CA_BUNDLE" not in env
                    assert "NODE_EXTRA_CA_CERTS" not in env

    def test_custom_configmap_name_flows_into_both_trigger_templates(self):
        for name in ("darwin-ephemeral-agent", "darwin-squad-agent"):
            task_spec = _trigger_template_task_spec(
                name,
                "--set", "trustedCaBundle.enabled=true",
                "--set", "trustedCaBundle.configMapName=custom-ca",
            )
            volumes = _ca_volumes(task_spec)
            assert len(volumes) == 1, f"{name} missing trusted-ca-bundle volume"
            assert volumes[0]["configMap"]["name"] == "custom-ca"
            assert "optional" not in volumes[0]["configMap"]

    @pytest.mark.parametrize("ssl_verify", ["true", "/etc/ssl/certs/corp-gitlab-ca.pem"])
    def test_gitlab_ssl_verify_exports_on_agents_and_not_keeper(self, ssl_verify):
        ephemeral = _trigger_template_task_spec(
            "darwin-ephemeral-agent", "--set", f"gitlab.sslVerify={ssl_verify}"
        )
        assert _env(_by_name(ephemeral["steps"], "agent")).get("GITLAB_SSL_VERIFY") == ssl_verify

        squad = _trigger_template_task_spec(
            "darwin-squad-agent", "--set", f"gitlab.sslVerify={ssl_verify}"
        )
        for role in SQUAD_ROLES:
            assert _env(_by_name(squad["sidecars"], role)).get("GITLAB_SSL_VERIFY") == ssl_verify
        assert "GITLAB_SSL_VERIFY" not in _env(_by_name(squad["steps"], "squad-keeper"))

    @pytest.mark.parametrize("ssl_verify", ["false", "0", "no", "off"])
    def test_gitlab_ssl_verify_disabled_fails_fast_in_eventlistener(self, tmp_path, ssl_verify):
        chart_dir = _isolated_eventlistener_chart(tmp_path)
        result = _render_helm(
            *EVENTLISTENER_BASE_ARGS,
            "--set", f"gitlab.sslVerify={ssl_verify}",
            chart_dir=chart_dir,
        )
        assert result.returncode != 0, (
            f"tekton-eventlistener.yaml must reject gitlab.sslVerify={ssl_verify!r} at render time"
        )
        assert "deployment.yaml" not in result.stderr
        assert "sslVerify" in result.stderr or "forbidden" in result.stderr

    @pytest.mark.parametrize("ssl_verify", ["false", "0", "no", "off"])
    def test_gitlab_ssl_verify_disabled_fails_fast_in_squad_agent(self, tmp_path, ssl_verify):
        """C1-3: isolate squad-agent guard by stripping ephemeral-agent TriggerTemplate."""
        chart_dir = _isolated_eventlistener_chart(tmp_path, strip_ephemeral=True)
        result = _render_helm(
            *EVENTLISTENER_BASE_ARGS,
            "--set", f"gitlab.sslVerify={ssl_verify}",
            chart_dir=chart_dir,
        )
        assert result.returncode != 0, (
            f"squad-agent TriggerTemplate must reject gitlab.sslVerify={ssl_verify!r} at render time"
        )
        assert "deployment.yaml" not in result.stderr
        assert "sslVerify" in result.stderr or "forbidden" in result.stderr

    @pytest.mark.parametrize("strip_ephemeral", [False, True])
    def test_gitlab_ssl_verify_slice_fails_fast(self, tmp_path, strip_ephemeral):
        """R5-6: non-string/non-bool slice value for gitlab.sslVerify fails fast."""
        chart_dir = _isolated_eventlistener_chart(tmp_path, strip_ephemeral=strip_ephemeral)
        result = _render_helm(
            *EVENTLISTENER_BASE_ARGS,
            "--set-json", 'gitlab.sslVerify=["false"]',
            chart_dir=chart_dir,
        )
        assert result.returncode != 0
        assert "deployment.yaml" not in result.stderr
        assert "string or bool" in result.stderr
