# BlackBoard/tests/test_helm_postgres_iam.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD tests for Helm PG16 decoupling, secrets, RBAC/SA widening (C6-L8), and 10-ensure-databases.sh (T-1, T-2, T-3).
# 2. [Pattern]: Layer 3 HelmProtocolDriver wraps `helm template` + `yaml.safe_load_all`; ShellInitDriver wraps `bash -eu` with stubbed `psql`.
"""ATDD specifications for Helm PostgreSQL 16 decoupling, RBAC widening, and init script."""
from __future__ import annotations

import stat
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
HELM_DIR = REPO_ROOT / "helm"
INIT_SCRIPT = HELM_DIR / "files" / "10-ensure-databases.sh"
COMPOSE_FILE = REPO_ROOT / "docker-compose.yml"


class HelmProtocolDriver:
    """Layer 3: Executes `helm template` and parses multi-document YAML."""

    def __init__(self, release: str = "darwin-brain") -> None:
        self.release = release

    def render(self, *set_args: str) -> list[dict[str, Any]]:
        cmd = ["helm", "template", self.release, str(HELM_DIR)]
        for arg in set_args:
            cmd.extend(["--set", arg])
        proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=30)
        assert proc.returncode == 0, f"helm template failed:\n{proc.stderr}"
        return [doc for doc in yaml.safe_load_all(proc.stdout) if isinstance(doc, dict)]


class HelmDSL:
    """Layer 2: Domain queries over rendered Kubernetes manifests."""

    def __init__(self, docs: list[dict[str, Any]], release: str = "darwin-brain") -> None:
        self.docs = docs
        self.release = release

    def find(self, kind: str, name: str | None = None) -> dict[str, Any] | None:
        for doc in self.docs:
            if doc.get("kind") == kind and (name is None or doc.get("metadata", {}).get("name") == name):
                return doc
        return None

    def deployment_env(self, deployment_name: str, container_name: str | None = None) -> dict[str, dict[str, Any]]:
        dep = self.find("Deployment", deployment_name)
        assert dep is not None, f"Deployment {deployment_name} not rendered"
        containers = dep["spec"]["template"]["spec"]["containers"]
        container = (
            next((c for c in containers if c["name"] == container_name), None)
            if container_name
            else containers[0]
        )
        assert container is not None, f"Container {container_name} missing in {deployment_name}"
        return {entry["name"]: entry for entry in container.get("env", [])}


class ShellInitDriver:
    """Layer 3: Runs helm/files/10-ensure-databases.sh under bash -eu with stubbed psql."""

    def run_sourced(self, tmp_path: Path, *, env_overrides: dict[str, str], psql_exit: int = 0) -> tuple[subprocess.CompletedProcess, Path, Path]:
        assert INIT_SCRIPT.exists(), f"Missing {INIT_SCRIPT}"
        args_log = tmp_path / "psql_args.log"
        stdin_log = tmp_path / "psql_stdin.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        psql_stub = bin_dir / "psql"
        psql_stub.write_text(
            "#!/usr/bin/env bash\n"
            f'printf "%s\\n" "$*" >> "{args_log}"\n'
            f'cat >> "{stdin_log}"\n'
            f"exit {psql_exit}\n"
        )
        psql_stub.chmod(psql_stub.stat().st_mode | stat.S_IXUSR)

        env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path)}
        env.update(env_overrides)
        cmd = [
            "bash", "-eu", "-c",
            f'source "{INIT_SCRIPT}"; echo "SURVIVED_SOURCE"',
        ]
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=15)
        return proc, args_log, stdin_log


class TestHelmPostgresDecouplingAndSecrets:
    """Layer 1: T-1 and T-2 — ArgoCD prune-safe shared PG16 & darwin.postgresSecretName."""

    @pytest.mark.parametrize(
        "overrides",
        [
            (),
            ("knowledgeGraph.enabled=false", "postgres.enabled=true"),
        ],
    )
    def test_t1_pg16_renders_independently_of_knowledge_graph(self, overrides):
        """Given default values OR knowledgeGraph.enabled=false with postgres.enabled=true
        When helm template renders
        Then kg-postgres Deployment (checksum/init-config), Service, PVC (Prune=false), NetworkPolicy (5432), and init ConfigMap render cleanly."""
        docs = HelmProtocolDriver().render(*overrides)
        dsl = HelmDSL(docs)

        pg_dep = dsl.find("Deployment", "darwin-brain-kg-postgres")
        assert pg_dep is not None, "Expected darwin-brain-kg-postgres Deployment"
        assert pg_dep["spec"]["selector"]["matchLabels"]["app"] == "darwin-kg-postgres"
        annotations = pg_dep["spec"]["template"]["metadata"].get("annotations", {})
        assert "checksum/init-config" in annotations and annotations["checksum/init-config"], (
            "Expected checksum/init-config annotation on kg-postgres pod template"
        )

        pg_svc = dsl.find("Service", "darwin-brain-kg-postgres")
        assert pg_svc is not None, "Expected darwin-brain-kg-postgres Service"
        assert pg_svc["spec"]["selector"]["app"] == "darwin-kg-postgres"

        pg_pvc = dsl.find("PersistentVolumeClaim", "darwin-brain-kg-postgres-data")
        assert pg_pvc is not None, "Expected darwin-brain-kg-postgres-data PVC"
        assert pg_pvc["metadata"].get("annotations", {}).get("argocd.argoproj.io/sync-options") == "Prune=false"

        init_cm = dsl.find("ConfigMap", "darwin-brain-postgres-start")
        assert init_cm is not None, "Expected darwin-brain-postgres-start ConfigMap"
        assert "10-ensure-databases.sh" in init_cm.get("data", {})

        netpol = next(
            (d for d in docs if d.get("kind") == "NetworkPolicy" and "postgres" in d.get("metadata", {}).get("name", "")),
            None,
        )
        assert netpol is not None, "Expected postgres NetworkPolicy"
        ingress_rules = netpol["spec"]["ingress"]
        ports = [p["port"] for rule in ingress_rules for p in rule.get("ports", [])]
        assert 5432 in ports
        from_selectors = [f.get("podSelector", {}).get("matchLabels", {}) for rule in ingress_rules for f in rule.get("from", [])]
        assert any(
            sel.get("app") == "darwin-brain" and sel.get("app.kubernetes.io/instance") == "darwin-brain"
            for sel in from_selectors
        ), (
            f"Expected NetworkPolicy to allow darwin.selectorLabels, got: {from_selectors}"
        )

    def test_t2_postgres_secret_rendering_and_shared_secret_name(self):
        """Given createSecret=false (default) vs createSecret=true vs secretName/existingSecret overrides
        When helm template renders
        Then Secret renders ONLY when createSecret=true and refs are empty, and KG/IAM passwords reference darwin.postgresSecretName."""
        driver = HelmProtocolDriver()

        # 1. Default: createSecret=false -> no kg-postgres Secret created
        default_docs = driver.render()
        assert HelmDSL(default_docs).find("Secret", "darwin-brain-kg-postgres") is None

        # 2. Explicit createSecret=true with empty refs -> Secret created
        created_docs = driver.render("postgres.createSecret=true")
        sec = HelmDSL(created_docs).find("Secret", "darwin-brain-kg-postgres")
        assert sec is not None
        assert "password" in (sec.get("stringData") or sec.get("data") or {})

        # 3. createSecret=true ignored if knowledgeGraph.secretName or postgres.existingSecret set
        override_docs = driver.render(
            "postgres.createSecret=true",
            "knowledgeGraph.secretName=darwin-blackboard-kg-postgres",
        )
        assert HelmDSL(override_docs).find("Secret", "darwin-brain-kg-postgres") is None
        assert HelmDSL(override_docs).find("Secret", "darwin-blackboard-kg-postgres") is None

        dsl = HelmDSL(override_docs)
        brain_env = dsl.deployment_env("darwin-brain-brain")
        pg_env = dsl.deployment_env("darwin-brain-kg-postgres")
        assert brain_env["KG_POSTGRES_PASSWORD"]["valueFrom"]["secretKeyRef"] == {
            "name": "darwin-blackboard-kg-postgres",
            "key": "password",
        }
        assert brain_env["IAM_PG_PASSWORD"]["valueFrom"]["secretKeyRef"] == {
            "name": "darwin-blackboard-kg-postgres",
            "key": "password",
        }
        assert pg_env["POSTGRESQL_PASSWORD"]["valueFrom"]["secretKeyRef"] == {
            "name": "darwin-blackboard-kg-postgres",
            "key": "password",
        }

        # 4. postgres.existingSecret takes precedence over knowledgeGraph.secretName
        existing_docs = driver.render(
            "postgres.createSecret=true",
            "postgres.existingSecret=explicit-pg-secret",
            "knowledgeGraph.secretName=darwin-blackboard-kg-postgres",
        )
        existing_env = HelmDSL(existing_docs).deployment_env("darwin-brain-brain")
        assert existing_env["IAM_PG_PASSWORD"]["valueFrom"]["secretKeyRef"]["name"] == "explicit-pg-secret"
        assert existing_env["KG_POSTGRES_PASSWORD"]["valueFrom"]["secretKeyRef"]["name"] == "explicit-pg-secret"

    def test_c6_l8_sa_rbac_and_email_domain_widened_for_iam_ocp_group_sync(self):
        """Given slackAccess.enabled=false, iam.enabled=true, iam.ocpGroupSync.enabled=true, emailDomain='redhat.com'
        When helm template renders (with observer=false and ephemeralAgents=false)
        Then ServiceAccount, slack-gate-reader ClusterRole/Binding, and SLACK_ACCESS_EMAIL_DOMAIN render while SLACK_ACCESS_ENABLED stays absent."""
        driver = HelmProtocolDriver()
        docs = driver.render(
            "observer.enabled=false",
            "ephemeralAgents.enabled=false",
            "slackAccess.enabled=false",
            "slackAccess.emailDomain=redhat.com",
            "iam.enabled=true",
            "iam.ocpGroupSync.enabled=true",
        )
        dsl = HelmDSL(docs)

        assert dsl.find("ServiceAccount", "darwin-brain-brain") is not None
        brain_dep = dsl.find("Deployment", "darwin-brain-brain")
        assert brain_dep["spec"]["template"]["spec"].get("serviceAccountName") == "darwin-brain-brain"
        assert dsl.find("ClusterRole", "darwin-brain-slack-gate-reader") is not None
        assert dsl.find("ClusterRoleBinding", "darwin-brain-slack-gate-reader") is not None

        env = dsl.deployment_env("darwin-brain-brain")
        assert env.get("SLACK_ACCESS_EMAIL_DOMAIN", {}).get("value") == "redhat.com"
        assert "SLACK_ACCESS_ENABLED" not in env
        assert env.get("IAM_ENABLED", {}).get("value") == "true"
        assert env.get("IAM_OCP_GROUP_SYNC_ENABLED", {}).get("value") == "true"

        # When iam.enabled=false and slackAccess.enabled=false, slack-gate-reader must NOT render
        disabled_docs = driver.render(
            "observer.enabled=false",
            "ephemeralAgents.enabled=false",
            "slackAccess.enabled=false",
            "iam.enabled=false",
            "iam.ocpGroupSync.enabled=true",
        )
        assert HelmDSL(disabled_docs).find("ClusterRole", "darwin-brain-slack-gate-reader") is None

    def test_t2_pr2_onboarding_helm_env_and_secret_rendering(self):
        """Given iam.treatMissingGroupsAsEmpty=true, dex.enabled=false, headhunter=null, dex.loginDisclaimer='Policy', and iam.onboardingHmacSecretName='my-hmac-secret'
        When helm template renders (and when dex.loginDisclaimer='')
        Then OIDC_TREAT_MISSING_GROUPS_AS_EMPTY, a single top-level DEX_LOGIN_DISCLAIMER, and DARWIN_ONBOARDING_HMAC_SECRET secretKeyRef render accurately."""
        driver = HelmProtocolDriver()
        docs = driver.render(
            "iam.treatMissingGroupsAsEmpty=true",
            "dex.enabled=false",
            "headhunter=null",
            "dex.loginDisclaimer=Policy",
            "iam.onboardingHmacSecretName=my-hmac-secret",
        )
        dsl = HelmDSL(docs)
        dep = dsl.find("Deployment", "darwin-brain-brain")
        assert dep is not None
        raw_env = dep["spec"]["template"]["spec"]["containers"][0].get("env", [])
        disclaimer_entries = [e for e in raw_env if e.get("name") == "DEX_LOGIN_DISCLAIMER"]
        assert len(disclaimer_entries) == 1, f"Expected single top-level DEX_LOGIN_DISCLAIMER, got {disclaimer_entries}"
        assert disclaimer_entries[0].get("value") == "Policy"

        env = dsl.deployment_env("darwin-brain-brain")
        assert env.get("OIDC_TREAT_MISSING_GROUPS_AS_EMPTY", {}).get("value") == "true"
        assert env.get("DARWIN_ONBOARDING_HMAC_SECRET", {}).get("valueFrom", {}).get("secretKeyRef") == {
            "name": "my-hmac-secret",
            "key": "onboarding-hmac-secret",
        }

        empty_docs = driver.render("dex.loginDisclaimer=", "iam.onboardingHmacSecretName=")
        empty_env = HelmDSL(empty_docs).deployment_env("darwin-brain-brain")
        assert "DEX_LOGIN_DISCLAIMER" not in empty_env
        assert "DARWIN_ONBOARDING_HMAC_SECRET" not in empty_env

    def test_kg_postgres_pdb_renders_and_matches_selector(self):
        """Given default or postgres.enabled=true vs both disabled, kg-postgres PDB renders iff enabled and matches Deployment selector."""
        driver = HelmProtocolDriver()
        for overrides in [(), ("knowledgeGraph.enabled=false", "postgres.enabled=true"), ("redis.enabled=false",)]:
            dsl = HelmDSL(driver.render(*overrides))
            pdb = dsl.find("PodDisruptionBudget", "darwin-brain-kg-postgres")
            assert pdb is not None, f"Expected kg-postgres PDB for overrides={overrides}"
            assert pdb["apiVersion"] == "policy/v1"
            assert pdb["spec"]["minAvailable"] == 1
            pg_dep = dsl.find("Deployment", "darwin-brain-kg-postgres")
            assert pg_dep is not None
            match_labels = pdb["spec"]["selector"]["matchLabels"]
            assert match_labels == pg_dep["spec"]["selector"]["matchLabels"]
            pod_labels = pg_dep["spec"]["template"]["metadata"]["labels"]
            assert all(pod_labels.get(k) == v for k, v in match_labels.items())

        disabled_docs = driver.render("knowledgeGraph.enabled=false", "postgres.enabled=false", "iam.enabled=false")
        assert HelmDSL(disabled_docs).find("PodDisruptionBudget", "darwin-brain-kg-postgres") is None


class TestInitScriptAndCompose:
    """Layer 1: T-3 — 10-ensure-databases.sh safe under bash -eu source and Compose :ro,z mount."""

    def test_t3_compose_mounts_single_file_init_script_ro_z(self):
        assert COMPOSE_FILE.exists(), "Missing docker-compose.yml"
        compose = yaml.safe_load(COMPOSE_FILE.read_text())
        services = compose.get("services", {})
        pg = services.get("postgres")
        assert pg is not None, "Expected postgres service in docker-compose.yml"
        volumes = pg.get("volumes", [])
        assert any(
            "./helm/files/10-ensure-databases.sh:/docker-entrypoint-initdb.d/10-ensure-databases.sh:ro,z" in str(v)
            for v in volumes
        ), f"Expected :ro,z single-file mount of 10-ensure-databases.sh, got: {volumes}"

    def test_t3_ensure_databases_passes_d_postgres_and_survives_source_under_set_eu(self, tmp_path):
        driver = ShellInitDriver()
        proc, args_log, stdin_log = driver.run_sourced(
            tmp_path,
            env_overrides={"POSTGRESQL_USER": "darwin"},
            psql_exit=0,
        )
        assert proc.returncode == 0, f"stderr: {proc.stderr}"
        assert "SURVIVED_SOURCE" in proc.stdout
        args_text = args_log.read_text()
        assert "-d postgres" in args_text, f"Expected -d postgres in psql args, got: {args_text}"
        assert "-v owner=darwin" in args_text
        stdin_text = stdin_log.read_text()
        assert "\\gexec" in stdin_text

    def test_t3_ensure_databases_warns_nonfatally_on_psql_error_or_bad_identifier(self, tmp_path):
        driver = ShellInitDriver()

        proc_err, _, _ = driver.run_sourced(
            tmp_path / "err",
            env_overrides={"POSTGRESQL_USER": "darwin"},
            psql_exit=2,
        )
        assert proc_err.returncode == 0
        assert "SURVIVED_SOURCE" in proc_err.stdout
        assert "WARN" in proc_err.stderr

        proc_bad_id, _, _ = driver.run_sourced(
            tmp_path / "bad_id",
            env_overrides={"POSTGRESQL_USER": "bad;drop"},
            psql_exit=0,
        )
        assert proc_bad_id.returncode == 0
        assert "SURVIVED_SOURCE" in proc_bad_id.stdout
        assert "WARN" in proc_bad_id.stderr

    def test_t3_ensure_databases_runs_separate_psql_per_database(self, tmp_path):
        driver = ShellInitDriver()
        proc, args_log, stdin_log = driver.run_sourced(
            tmp_path / "per_db",
            env_overrides={"POSTGRESQL_USER": "darwin"},
            psql_exit=0,
        )
        assert proc.returncode == 0 and "SURVIVED_SOURCE" in proc.stdout
        calls = [line for line in args_log.read_text().splitlines() if line.strip()]
        assert len(calls) == 3, f"Expected 3 separate psql calls, got {len(calls)}: {calls}"
        for line in calls:
            assert "-d postgres" in line
            assert "-v owner=darwin" in line
            assert "-v db=" in line
        joined = "\n".join(calls)
        for db_name in ("darwin_iam", "knowledge_graph", "darwin_events"):
            assert f"-v db={db_name}" in joined
        assert "\\gexec" in stdin_log.read_text()
