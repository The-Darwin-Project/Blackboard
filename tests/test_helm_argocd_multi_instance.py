# BlackBoard/tests/test_helm_argocd_multi_instance.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD tests for Step 6 Helm chart multi-instance ArgoCD seed env, least-privilege RBAC, Secret label, and operator docs (T-14, G1, F-1, F-4, C-1).
# 2. [Pattern]: Layer 3 HelmProtocolDriver wraps `helm template` + `yaml.safe_load_all`; matches tests/test_helm_postgres_iam.py style.
"""ATDD specifications for Helm multi-instance ArgoCD seed env, RBAC, Secret labeling, and docs."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
HELM_DIR = REPO_ROOT / "helm"
HELM_README = HELM_DIR / "README.md"
DEPLOYMENT_DOC = REPO_ROOT / "docs" / "deployment.md"

ARGOCD_SECRET_TYPE_LABEL = "darwin.io/secret-type"


class HelmProtocolDriver:
    """Layer 3: Executes `helm template` and parses multi-document YAML."""

    def __init__(self, release: str = "darwin-brain", namespace: str = "darwin") -> None:
        self.release = release
        self.namespace = namespace

    def render(self, *set_args: str) -> list[dict[str, Any]]:
        cmd = [
            "helm",
            "template",
            self.release,
            str(HELM_DIR),
            "--namespace",
            self.namespace,
        ]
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

    def find_all(self, kind: str) -> list[dict[str, Any]]:
        return [doc for doc in self.docs if doc.get("kind") == kind]

    def find_by_suffix(self, kind: str, suffix: str) -> dict[str, Any] | None:
        for doc in self.docs:
            name = doc.get("metadata", {}).get("name", "")
            if doc.get("kind") == kind and name.endswith(suffix):
                return doc
        return None

    def brain_deployment(self) -> dict[str, Any]:
        dep = self.find("Deployment", f"{self.release}-brain")
        assert dep is not None, f"Deployment {self.release}-brain not rendered"
        return dep

    def brain_raw_env(self) -> list[dict[str, Any]]:
        containers = self.brain_deployment()["spec"]["template"]["spec"]["containers"]
        return list(containers[0].get("env", []))

    def env_entries(self, env_name: str) -> list[dict[str, Any]]:
        return [entry for entry in self.brain_raw_env() if entry.get("name") == env_name]

    def env_map(self) -> dict[str, dict[str, Any]]:
        return {entry["name"]: entry for entry in self.brain_raw_env()}


class TestHelmArgoCDMultiInstance:
    """Layer 1: T-14 — Helm Brain seed env, SA binding, least-privilege RBAC, Secret label & docs."""

    def test_t14_minimal_argocd_mode_binds_sa_injects_seed_env_and_least_privilege_rbac(self):
        """Given argocd.enabled=true, argocdObserver.enabled=true, observer=false,
        ephemeralAgents=false, slackAccess=false, iam.ocpGroupSync=false, and headhunter=null
        When helm template renders
        Then release ServiceAccount renders and binds to Brain pod (C-1),
        POD_NAMESPACE renders exactly once (unconditional),
        ARGOCD_SERVER/ARGOCD_INSECURE/ARGOCD_DEFAULT_SECRET_NAME render with default secret name,
        Role/RoleBinding argocd-secret-reader grant ONLY secrets:get (F-4),
        and ClusterRole cluster-reader does NOT render."""
        driver = HelmProtocolDriver()
        docs = driver.render(
            "argocd.enabled=true",
            "argocd.server=argocd-server.argocd.svc.cluster.local:443",
            "argocd.insecure=false",
            "argocdObserver.enabled=true",
            "observer.enabled=false",
            "ephemeralAgents.enabled=false",
            "slackAccess.enabled=false",
            "iam.ocpGroupSync.enabled=false",
            "headhunter=null",
        )
        dsl = HelmDSL(docs)

        sa_name = f"{driver.release}-brain"
        assert dsl.find("ServiceAccount", sa_name) is not None, (
            f"Expected ServiceAccount {sa_name} when argocdObserver/argocd enabled (C-1)"
        )
        pod_spec = dsl.brain_deployment()["spec"]["template"]["spec"]
        assert pod_spec.get("serviceAccountName") == sa_name, (
            f"Expected Brain serviceAccountName={sa_name}, got {pod_spec.get('serviceAccountName')!r} (C-1)"
        )

        pod_ns_entries = dsl.env_entries("POD_NAMESPACE")
        assert len(pod_ns_entries) == 1, (
            f"Expected exactly 1 POD_NAMESPACE env entry with headhunter=null and ephemeralAgents=false, got {pod_ns_entries}"
        )
        assert pod_ns_entries[0].get("valueFrom") == {"fieldRef": {"fieldPath": "metadata.namespace"}}

        env = dsl.env_map()
        assert env.get("ARGOCD_SERVER", {}).get("value") == "argocd-server.argocd.svc.cluster.local:443"
        assert env.get("ARGOCD_INSECURE", {}).get("value") == "false"
        assert env.get("ARGOCD_DEFAULT_SECRET_NAME", {}).get("value") == f"{driver.release}-argocd"

        secret_role = dsl.find_by_suffix("Role", "argocd-secret-reader")
        assert secret_role is not None, "Expected namespace Role ending in argocd-secret-reader (F-4)"
        assert secret_role["metadata"].get("namespace") == driver.namespace
        rules = secret_role.get("rules", [])
        assert rules == [
            {"apiGroups": [""], "resources": ["secrets"], "verbs": ["get"]},
        ], f"argocd-secret-reader must grant ONLY secrets:get, got: {rules}"

        secret_rb = dsl.find_by_suffix("RoleBinding", "argocd-secret-reader")
        assert secret_rb is not None, "Expected RoleBinding ending in argocd-secret-reader (F-4)"
        assert secret_rb["metadata"].get("namespace") == driver.namespace
        assert secret_rb["roleRef"] == {
            "kind": "Role",
            "name": secret_role["metadata"]["name"],
            "apiGroup": "rbac.authorization.k8s.io",
        }
        assert secret_rb["subjects"] == [
            {"kind": "ServiceAccount", "name": sa_name, "namespace": driver.namespace},
        ]

        assert dsl.find_by_suffix("ClusterRole", "cluster-reader") is None, (
            "ClusterRole cluster-reader must NOT render when observer.enabled=false (F-4)"
        )
        assert dsl.find_by_suffix("ClusterRoleBinding", "cluster-reader") is None, (
            "ClusterRoleBinding cluster-reader must NOT render when observer.enabled=false (F-4)"
        )
        for kind in ("Role", "ClusterRole"):
            for role in dsl.find_all(kind):
                for rule in role.get("rules", []):
                    if "pods" in rule.get("resources", []):
                        assert "delete" not in rule.get("verbs", []), (
                            f"{kind}/{role['metadata']['name']} unexpectedly grants pods:delete"
                        )

    def test_t14_existing_secret_overrides_argocd_default_secret_name(self):
        """Given argocd.enabled=true and argocd.existingSecret='custom-argocd-creds'
        When helm template renders
        Then ARGOCD_DEFAULT_SECRET_NAME uses 'custom-argocd-creds' and no placeholder Secret renders."""
        driver = HelmProtocolDriver()
        docs = driver.render(
            "argocd.enabled=true",
            "argocd.existingSecret=custom-argocd-creds",
            "argocd.server=https://argocd.example.com",
            "headhunter=null",
            "ephemeralAgents.enabled=false",
        )
        dsl = HelmDSL(docs)
        env = dsl.env_map()

        assert env.get("ARGOCD_DEFAULT_SECRET_NAME", {}).get("value") == "custom-argocd-creds"
        assert env.get("ARGOCD_INSECURE", {}).get("value") == "true"
        assert dsl.find("Secret", f"{driver.release}-argocd") is None

    def test_t14_observer_enabled_keeps_cluster_reader_and_skips_redundant_secret_reader(self):
        """Given observer.enabled=true and argocdObserver.enabled=true
        When helm template renders
        Then metrics-reader and cluster-reader still render and standalone argocd-secret-reader does NOT render."""
        driver = HelmProtocolDriver()
        docs = driver.render(
            "observer.enabled=true",
            "argocdObserver.enabled=true",
            "argocd.enabled=true",
        )
        dsl = HelmDSL(docs)

        assert dsl.find("Role", f"{driver.release}-metrics-reader") is not None
        assert dsl.find("RoleBinding", f"{driver.release}-metrics-reader") is not None
        assert dsl.find("ClusterRole", f"{driver.release}-cluster-reader") is not None
        assert dsl.find("ClusterRoleBinding", f"{driver.release}-cluster-reader") is not None
        assert dsl.find_by_suffix("Role", "argocd-secret-reader") is None
        assert dsl.find_by_suffix("RoleBinding", "argocd-secret-reader") is None

        pod_ns_entries = dsl.env_entries("POD_NAMESPACE")
        assert len(pod_ns_entries) == 1, f"Expected no duplicate POD_NAMESPACE env, got {pod_ns_entries}"

    def test_t14_argocd_disabled_omits_seed_env_and_secret_reader_rbac(self):
        """Given argocd.enabled=false, argocdObserver.enabled=false, and observer.enabled=false
        When helm template renders
        Then ARGOCD_SERVER, ARGOCD_INSECURE, ARGOCD_DEFAULT_SECRET_NAME are absent
        and argocd-secret-reader Role/RoleBinding do NOT render."""
        driver = HelmProtocolDriver()
        docs = driver.render(
            "argocd.enabled=false",
            "argocdObserver.enabled=false",
            "observer.enabled=false",
            "ephemeralAgents.enabled=false",
            "headhunter=null",
        )
        dsl = HelmDSL(docs)
        env = dsl.env_map()

        assert "ARGOCD_SERVER" not in env
        assert "ARGOCD_INSECURE" not in env
        assert "ARGOCD_DEFAULT_SECRET_NAME" not in env
        assert dsl.find_by_suffix("Role", "argocd-secret-reader") is None
        assert dsl.find_by_suffix("RoleBinding", "argocd-secret-reader") is None
        assert len(dsl.env_entries("POD_NAMESPACE")) == 1

    def test_t14_secret_argocd_carries_secret_type_label(self):
        """Given argocd.enabled=true and argocd.existingSecret=''
        When helm template renders
        Then generated ArgoCD Secret carries label darwin.io/secret-type: argocd (G1)."""
        driver = HelmProtocolDriver()
        docs = driver.render("argocd.enabled=true", "argocd.existingSecret=")
        dsl = HelmDSL(docs)

        secret = dsl.find("Secret", f"{driver.release}-argocd")
        assert secret is not None, f"Expected placeholder Secret {driver.release}-argocd"
        labels = secret.get("metadata", {}).get("labels", {})
        assert labels.get(ARGOCD_SECRET_TYPE_LABEL) == "argocd", (
            f"Expected {ARGOCD_SECRET_TYPE_LABEL}=argocd on {driver.release}-argocd, got labels={labels}"
        )

    def test_t14_tekton_eventlistener_retains_single_argocd_secret_mount(self):
        """Given ephemeralAgents.enabled=true and argocd.enabled=true
        When helm template renders
        Then TriggerTemplate still mounts the single ArgoCD secret at /secrets/argocd."""
        driver = HelmProtocolDriver()
        docs = driver.render(
            "ephemeralAgents.enabled=true",
            "argocd.enabled=true",
            "argocd.existingSecret=darwin-argocd-creds",
            "argocd.server=argocd-server.argocd.svc.cluster.local:443",
        )
        dsl = HelmDSL(docs)

        tt = dsl.find("TriggerTemplate", f"{driver.release}-ephemeral-agent")
        assert tt is not None, f"Expected TriggerTemplate {driver.release}-ephemeral-agent"
        task_spec = tt["spec"]["resourcetemplates"][0]["spec"]["taskSpec"]
        volumes = {v["name"]: v for v in task_spec.get("volumes", [])}
        assert volumes.get("argocd-secret", {}).get("secret", {}).get("secretName") == "darwin-argocd-creds"

        step_env = {e["name"]: e for e in task_spec["steps"][0].get("env", [])}
        assert step_env.get("ARGOCD_SERVER", {}).get("value") == "argocd-server.argocd.svc.cluster.local:443"
        assert step_env.get("ARGOCD_INSECURE", {}).get("value") == "true"

        mounts = {m["name"]: m for m in task_spec["steps"][0].get("volumeMounts", [])}
        assert mounts.get("argocd-secret", {}).get("mountPath") == "/secrets/argocd"

    def test_t14_docs_document_argocd_secret_contract_and_rbac(self):
        """Given helm/README.md and docs/deployment.md
        When inspected for the multi-instance ArgoCD Secret & RBAC contract (G1, F-4)
        Then both documents mention darwin.io/secret-type: argocd, auth-token, optional server, and argocd-secret-reader."""
        for doc_path in (HELM_README, DEPLOYMENT_DOC):
            assert doc_path.exists(), f"Missing {doc_path}"
            text = doc_path.read_text(encoding="utf-8")
            assert f"{ARGOCD_SECRET_TYPE_LABEL}: argocd" in text, (
                f"{doc_path} must document label '{ARGOCD_SECRET_TYPE_LABEL}: argocd'"
            )
            assert "auth-token" in text, f"{doc_path} must document required 'auth-token' key"
            assert "server" in text and "optional" in text.lower(), (
                f"{doc_path} must document optional 'server' key"
            )
            assert "argocd-secret-reader" in text, (
                f"{doc_path} must document least-privilege 'argocd-secret-reader' RBAC"
            )
