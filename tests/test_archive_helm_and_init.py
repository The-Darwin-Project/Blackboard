# BlackBoard/tests/test_archive_helm_and_init.py
# @ai-rules:
# 1. [Pattern]: Plan step-1 (VMER-2983) 4-layer ATDD -- T-8 Helm archivist Deployment, NetworkPolicies, Redis
#    hardening/maxmemory, 20Gi sizing, darwin_events init DB, compose untouched.
# 2. [Constraint]: Module name contains "helm" so `pytest -k helm` selects every case here; skips cleanly without helm.
# 3. [Gotcha]: Selector assertions use subset semantics (policy selector labels ⊆ target pod labels).
from __future__ import annotations

import shutil
import subprocess

import pytest
import yaml

from tests.archive_dsl import HELM_DIR, INIT_SCRIPT, REPO_ROOT, HelmManifests, HelmRenderDriver, run_init_script

pytestmark = pytest.mark.skipif(shutil.which("helm") is None, reason="helm binary not installed")

ENABLED = "archivistWorker.enabled=true"


def _subset(selector: dict, labels: dict) -> bool:
    return bool(selector) and all(labels.get(k) == v for k, v in selector.items())


@pytest.fixture(scope="module")
def helm() -> HelmRenderDriver:
    return HelmRenderDriver()


@pytest.fixture(scope="module")
def default_render(helm) -> HelmManifests:
    return helm.render()


@pytest.fixture(scope="module")
def enabled_render(helm) -> HelmManifests:
    return helm.render(ENABLED)


class TestHelmArchivistDeployment:
    """Given archivistWorker.enabled, When rendered, Then a single Recreate worker Deployment exists."""

    def test_helm_default_render_has_no_archivist_deployment(self, default_render):
        assert default_render.find("Deployment", "archivist") is None

    def test_helm_enabled_renders_singleton_recreate_worker(self, enabled_render):
        dep = enabled_render.find("Deployment", "archivist")
        assert dep is not None, "archivist Deployment not rendered"
        assert dep["spec"]["replicas"] == 1
        assert dep["spec"]["strategy"]["type"] == "Recreate"
        c = HelmManifests.container(dep)
        assert c.get("command", []) + c.get("args", []) == ["python", "src/archivist_worker.py"]
        assert HelmManifests.pod_labels(dep).get("app") == "darwin-archivist"

    def test_helm_worker_env_orders_password_before_url_and_omits_proxy_secret(self, enabled_render):
        dep = enabled_render.find("Deployment", "archivist")
        assert dep is not None
        names = HelmManifests.env_names(dep)
        assert names.index("KG_POSTGRES_PASSWORD") < names.index("KG_POSTGRES_URL")
        assert "DARWIN_TASK_TOKEN_MODE" in names and "DEX_ENABLED" in names
        assert "TRUSTED_PROXY_SECRET" not in names

    def test_helm_enabled_without_any_postgres_fails_render(self, helm):
        # iam.enabled=false isolates the archivist guard from the pre-existing IAM postgres guard.
        proc, _ = helm.run(ENABLED, "postgres.enabled=false", "knowledgeGraph.enabled=false", "iam.enabled=false")
        assert proc.returncode != 0
        assert "archivist" in proc.stderr.lower()

    def test_helm_worker_sweeper_liveness_max_age_default_is_720(self):
        v = yaml.safe_load((HELM_DIR / "values.yaml").read_text())
        assert v["archivistWorker"]["sweeperLivenessMaxAgeSeconds"] == 720

    def test_helm_worker_liveness_probe_checks_dual_heartbeats_and_boot_grace(self, helm, enabled_render, tmp_path):
        import sys
        import os

        dep = enabled_render.find("Deployment", "archivist")
        assert dep is not None
        cmd = HelmManifests.container(dep)["livenessProbe"]["exec"]["command"]
        assert cmd[:2] in (["python", "-c"], ["python3", "-c"])
        script = cmd[2]
        for marker in ("/tmp/.archivist_healthy", "/tmp/.archivist_sweeper_healthy", "/tmp/.archivist_boot", "300", "720"):
            assert marker in script, f"Expected {marker!r} in liveness probe script: {script}"

        custom_dep = helm.render(ENABLED, "archivistWorker.sweeperLivenessMaxAgeSeconds=900").find("Deployment", "archivist")
        assert "900" in HelmManifests.container(custom_dep)["livenessProbe"]["exec"]["command"][2]

        healthy_f = tmp_path / ".archivist_healthy"
        sweeper_f = tmp_path / ".archivist_sweeper_healthy"
        boot_f = tmp_path / ".archivist_boot"
        isolated = (
            script.replace("/tmp/.archivist_sweeper_healthy", str(sweeper_f))
            .replace("/tmp/.archivist_healthy", str(healthy_f))
            .replace("/tmp/.archivist_boot", str(boot_f))
        )

        def _run_probe() -> int:
            return subprocess.run([sys.executable, "-c", isolated], capture_output=True, text=True, timeout=10).returncode

        import time
        now = time.time()

        # 0. Missing .archivist_healthy (OSError) -> exit 1; healthy present without boot/sweeper -> exit 1
        assert _run_probe() == 1
        healthy_f.write_text("1")
        os.utime(healthy_f, (now - 10, now - 10))
        assert _run_probe() == 1

        # 1. Healthy fresh + boot fresh + sweeper absent -> pass (startup grace)
        boot_f.write_text("1")
        os.utime(boot_f, (now - 10, now - 10))
        assert _run_probe() == 0

        # 2. Healthy fresh + boot stale (>=720s) + sweeper absent -> fail
        os.utime(boot_f, (now - 725, now - 725))
        assert _run_probe() != 0

        # 3. Healthy fresh + boot fresh + sweeper stale (>=720s) -> fail
        os.utime(boot_f, (now - 10, now - 10))
        sweeper_f.write_text("1")
        os.utime(sweeper_f, (now - 725, now - 725))
        assert _run_probe() != 0

        # 4. Healthy stale (>=300s) + sweeper fresh -> fail
        os.utime(healthy_f, (now - 305, now - 305))
        os.utime(sweeper_f, (now - 10, now - 10))
        assert _run_probe() != 0

        # 5. Healthy fresh + sweeper fresh (even if boot is old) -> pass
        os.utime(healthy_f, (now - 10, now - 10))
        os.utime(boot_f, (now - 2000, now - 2000))
        assert _run_probe() == 0


class TestHelmBrainArchiveEnv:
    """Given the Brain Deployment, When rendered, Then archive tiering env is wired from values."""

    @pytest.mark.parametrize("set_args,expected", [((), "false"), ((ENABLED,), "true")])
    def test_helm_brain_archivist_worker_external_flag(self, helm, set_args, expected):
        brain = helm.render(*set_args).deployment("-brain")
        assert brain is not None
        assert str(HelmManifests.env_value(brain, "ARCHIVIST_WORKER_EXTERNAL")).lower() == expected

    def test_helm_brain_has_archive_read_and_pg_env(self, default_render):
        names = HelmManifests.env_names(default_render.deployment("-brain"))
        assert "ARCHIVE_READ_ENABLED" in names
        assert any(n.startswith("ARCHIVE_PG_") for n in names), names


class TestHelmArchiveNetworkPolicies:
    """Given zero-secret Qdrant/Redis/PG, When rendered, Then NetworkPolicies admit Brain + archivist only."""

    def test_helm_qdrant_networkpolicy_selects_qdrant_pods_on_6333_6334(self, enabled_render):
        pol = enabled_render.find("NetworkPolicy", "qdrant")
        qdrant = enabled_render.deployment("-qdrant")
        assert pol is not None and qdrant is not None
        assert _subset(pol["spec"]["podSelector"]["matchLabels"], HelmManifests.pod_labels(qdrant))
        ports = {p["port"] for rule in pol["spec"]["ingress"] for p in rule.get("ports", [])}
        assert {6333, 6334} <= ports

    @pytest.mark.parametrize("policy", ["redis-ingress", "postgres-ingress", "qdrant"])
    def test_helm_policies_admit_archivist_pods(self, enabled_render, policy):
        pol = enabled_render.find("NetworkPolicy", policy)
        archivist = enabled_render.find("Deployment", "archivist")
        assert pol is not None and archivist is not None
        labels = HelmManifests.pod_labels(archivist)
        selectors = [f["podSelector"]["matchLabels"] for rule in pol["spec"]["ingress"]
                     for f in rule.get("from", []) if "podSelector" in f]
        assert any(_subset(s, labels) for s in selectors), f"{policy} does not admit archivist {labels}"


class TestHelmRedisHardening:
    """Given Redis holds the warm tier, When rendered, Then dangerous commands are disabled and maxmemory is opt-in."""

    @staticmethod
    def _args(render: HelmManifests) -> list[str]:
        return [str(a) for a in HelmManifests.container(render.deployment("-redis")).get("args", [])]

    def test_helm_redis_renames_flushall_flushdb_debug(self, default_render):
        args = self._args(default_render)
        for cmd in ("FLUSHALL", "FLUSHDB", "DEBUG"):
            idx = [i for i, a in enumerate(args) if a == "--rename-command" and args[i + 1] == cmd]
            assert idx and args[idx[0] + 2] == "", f"{cmd} not disabled: {args}"

    def test_helm_redis_maxmemory_absent_by_default_and_noeviction_when_set(self, helm, default_render):
        assert "--maxmemory" not in self._args(default_render)
        args = self._args(helm.render("redis.maxmemory=5120mb"))
        assert args[args.index("--maxmemory") + 1] == "5120mb"
        assert args[args.index("--maxmemory-policy") + 1] == "noeviction"

    def test_helm_redis_pvc_is_prune_protected(self, default_render):
        pvc = next(d for d in default_render.docs
                   if d["kind"] == "PersistentVolumeClaim" and d["metadata"]["name"].endswith("-redis-data"))
        assert "Prune=false" in str((pvc["metadata"].get("annotations") or {}).values())

    def test_helm_redis_startup_probe_and_rendered_resources(self, default_render):
        redis_c = HelmManifests.container(default_render.deployment("-redis"))
        sp = redis_c["startupProbe"]
        assert sp["tcpSocket"]["port"] == 6379
        assert sp["periodSeconds"] == 10
        assert sp["failureThreshold"] == 72
        assert redis_c["resources"] == {
            "requests": {"memory": "8Gi", "cpu": "100m"},
            "limits": {"memory": "8Gi", "cpu": 6},
        }
        kg_c = HelmManifests.container(default_render.deployment("-kg-postgres"))
        assert kg_c["resources"] == {
            "requests": {"memory": "4Gi", "cpu": "250m"},
            "limits": {"memory": "4Gi", "cpu": "2"},
        }


class TestHelmArchiveValues:
    """Given 7d warm + PG cold tiers, When values load, Then sizing and toggles match the rollout plan."""

    def test_helm_values_sizing_and_archive_toggles(self):
        v = yaml.safe_load((HELM_DIR / "values.yaml").read_text())
        assert v["redis"]["resources"]["requests"]["memory"] == "8Gi"
        assert v["redis"]["resources"]["requests"]["cpu"] == "100m"
        assert v["redis"]["resources"]["limits"]["memory"] == "8Gi"
        assert str(v["redis"]["resources"]["limits"]["cpu"]) == "6"
        assert v["redis"]["persistence"]["size"] == "20Gi"
        assert v["redis"]["maxmemory"] == "" and v["redis"]["image"]["tag"] == "7-alpine"
        kg = v["knowledgeGraph"]
        assert kg["persistence"]["size"] == "20Gi"
        assert kg["resources"]["requests"]["memory"] == "4Gi"
        assert kg["resources"]["requests"]["cpu"] == "250m"
        assert kg["resources"]["limits"]["memory"] == "4Gi"
        assert str(kg["resources"]["limits"]["cpu"]) == "2"
        assert v["archivistWorker"]["enabled"] is False
        assert v["archive"]["readEnabled"] is False

    def test_helm_kg_postgres_receives_archive_db_name(self, default_render):
        names = HelmManifests.env_names(default_render.deployment("-kg-postgres"))
        assert "ARCHIVE_PG_DB" in names


class TestHelmInitScriptArchiveDb:
    """Given the shared PG16 init script, When sourced, Then darwin_events is ensured non-fatally."""

    def test_helm_init_script_creates_darwin_events_by_default(self, tmp_path):
        proc, args, stdin = run_init_script(tmp_path, {"POSTGRESQL_USER": "darwin"})
        assert proc.returncode == 0 and "SURVIVED_SOURCE" in proc.stdout
        assert "darwin_events" in args + stdin

    def test_helm_init_script_invalid_archive_db_warns_and_survives(self, tmp_path):
        proc, _, _ = run_init_script(tmp_path, {"POSTGRESQL_USER": "darwin", "ARCHIVE_PG_DB": "bad;drop"})
        assert proc.returncode == 0 and "SURVIVED_SOURCE" in proc.stdout
        assert "WARN" in proc.stderr
        assert "ARCHIVE_PG_DB" in INIT_SCRIPT.read_text()

    def test_helm_init_script_never_calls_exit(self):
        body = [ln.strip() for ln in INIT_SCRIPT.read_text().splitlines() if not ln.strip().startswith("#")]
        assert not any(ln == "exit" or ln.startswith("exit ") for ln in body)

    def test_helm_docker_compose_is_untouched(self):
        head = subprocess.run(["git", "show", "HEAD:docker-compose.yml"], cwd=str(REPO_ROOT),
                              capture_output=True, text=True, timeout=15)
        assert head.returncode == 0
        assert (REPO_ROOT / "docker-compose.yml").read_text() == head.stdout
