# BlackBoard/tests/test_archive_least_privilege_helm.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for VMER-3022 T-1..T-4 (Helm archive.roles least-privilege split,
#    fail-closed validateArchiveRoles guards, projected 0444 kg-postgres mounts, and template hygiene).
# 2. [Pattern]: Reuses HelmRenderDriver/HelmManifests from tests/archive_dsl.py; local _run_helm_raw
#    supports --set-string edge cases without mutating shared DSL.
# 3. [Constraint]: Companion init-script tests (T-5) live in test_archive_least_privilege_init_scripts.py.
#    Zero hardcoded home paths or file:// URIs.
"""ATDD specifications for VMER-3022 Helm archive.roles rendering and guards (T-1..T-4)."""
from __future__ import annotations

import base64
import re
import shutil
import subprocess
from typing import Any

import pytest
import yaml

from tests.archive_dsl import HELM_DIR, REPO_ROOT, HelmManifests, HelmRenderDriver

HELM_MISSING = shutil.which("helm") is None
requires_helm = pytest.mark.skipif(HELM_MISSING, reason="helm binary not installed")

ROLES_MOUNT_PATH = "/var/run/secrets/darwin-pg-roles"
ROLE_SECRET_SUFFIXES = ("-archive-rw", "-archive-ro", "-kg-rw")
STAGE2_DEV_ARGS = (
    "archivistWorker.enabled=true",
    "archive.roles.enabled=true",
    "archive.roles.createSecrets=true",
)
STAGE2_PROD_ARGS = (
    "archivistWorker.enabled=true",
    "archive.roles.enabled=true",
    "archive.roles.createSecrets=false",
    "archive.roles.rw.existingSecret=ext-archive-rw",
    "archive.roles.ro.existingSecret=ext-archive-ro",
    "archive.roles.kgRw.existingSecret=ext-kg-rw",
)
ROLE_ENV_NAMES = ("PG_ROLES_SECRET_DIR", "ARCHIVE_RW_USER", "ARCHIVE_RO_USER", "KG_RW_USER")
FORBIDDEN_PG_PASSWORD_ENVS = (
    "ARCHIVE_RW_PASSWORD",
    "ARCHIVE_RO_PASSWORD",
    "KG_RW_PASSWORD",
    "ARCHIVE_PG_PASSWORD",
    "KG_POSTGRES_PASSWORD",
)


# --------------------------------------------------------------------------- Helpers (Layers 2/3)
def _run_helm_raw(
    *set_args: str, set_string_args: tuple[str, ...] = ()
) -> tuple[subprocess.CompletedProcess[str], list[dict[str, Any]]]:
    cmd = ["helm", "template", "darwin-brain", str(HELM_DIR)]
    for arg in set_args:
        cmd.extend(["--set", arg])
    for arg in set_string_args:
        cmd.extend(["--set-string", arg])
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=60)
    docs = [d for d in yaml.safe_load_all(proc.stdout) if isinstance(d, dict)] if proc.returncode == 0 else []
    return proc, docs


def _env_map(dep: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {entry["name"]: entry for entry in HelmManifests.container(dep).get("env", [])}


def _secret_key_ref(env: dict[str, dict[str, Any]], name: str) -> dict[str, str]:
    entry = env.get(name)
    assert entry is not None, f"Missing env var {name}; present={sorted(env)}"
    return entry["valueFrom"]["secretKeyRef"]


def _secret_password(secret_doc: dict[str, Any]) -> str:
    string_data = secret_doc.get("stringData") or {}
    if "password" in string_data:
        return str(string_data["password"])
    data = secret_doc.get("data") or {}
    if "password" in data:
        return base64.b64decode(str(data["password"])).decode("utf-8")
    return ""


def _all_secrets(rendered: HelmManifests) -> list[dict[str, Any]]:
    return [d for d in rendered.docs if d.get("kind") == "Secret"]


def _role_secrets(rendered: HelmManifests) -> list[dict[str, Any]]:
    return [
        d for d in _all_secrets(rendered)
        if any(d.get("metadata", {}).get("name", "").endswith(suf) for suf in ROLE_SECRET_SUFFIXES)
    ]


def _referenced_secret_names(doc: dict[str, Any]) -> set[str]:
    found: set[str] = set()
    pod_spec = doc["spec"]["template"]["spec"]
    for container in pod_spec.get("containers", []) + pod_spec.get("initContainers", []):
        for env in container.get("env", []):
            ref = (env.get("valueFrom") or {}).get("secretKeyRef")
            if ref and ref.get("name"):
                found.add(ref["name"])
        for env_from in container.get("envFrom", []):
            ref = env_from.get("secretRef")
            if ref and ref.get("name"):
                found.add(ref["name"])
    for vol in pod_spec.get("volumes", []):
        if vol.get("secret", {}).get("secretName"):
            found.add(vol["secret"]["secretName"])
        for src in vol.get("projected", {}).get("sources", []):
            if src.get("secret", {}).get("name"):
                found.add(src["secret"]["name"])
    return found


def _projected_roles_volume(
    pg_dep: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]] | tuple[None, None]:
    pod_spec = pg_dep["spec"]["template"]["spec"]
    mounts = HelmManifests.container(pg_dep).get("volumeMounts", [])
    mount = next((m for m in mounts if m.get("mountPath") == ROLES_MOUNT_PATH), None)
    if mount is None:
        return None, None
    vol = next((v for v in pod_spec.get("volumes", []) if v.get("name") == mount["name"]), None)
    return mount, vol


@pytest.fixture(scope="module")
def helm() -> HelmRenderDriver:
    return HelmRenderDriver()


# --------------------------------------------------------------------------- T-1: Stage 1 backward compat
@requires_helm
class TestT1Stage1BackwardCompat:
    """Given default Stage 1 config (archive.roles.enabled=false), legacy owner creds remain unchanged."""

    def test_t1_default_values_keep_archive_roles_disabled(self):
        values = yaml.safe_load((HELM_DIR / "values.yaml").read_text())
        roles = values["archive"].get("roles")
        assert isinstance(roles, dict), "Expected archive.roles section in helm/values.yaml"
        assert roles.get("enabled") is False
        assert roles.get("createSecrets") is False

    def test_t1_default_archivist_render_preserves_legacy_owner_creds_and_no_role_secrets(self, helm):
        rendered = helm.render("archivistWorker.enabled=true")
        brain = rendered.deployment("-brain")
        archivist = rendered.deployment("-archivist")
        pg = rendered.deployment("-kg-postgres")
        assert brain is not None and archivist is not None and pg is not None

        brain_env = _env_map(brain)
        assert brain_env["ARCHIVE_PG_USER"]["value"] == "darwin"
        assert _secret_key_ref(brain_env, "ARCHIVE_PG_PASSWORD")["name"] == "darwin-brain-kg-postgres"

        arch_env = _env_map(archivist)
        arch_names = HelmManifests.env_names(archivist)
        assert arch_env["ARCHIVE_PG_USER"]["value"] == "darwin"
        assert _secret_key_ref(arch_env, "ARCHIVE_PG_PASSWORD")["name"] == "darwin-brain-kg-postgres"
        assert _secret_key_ref(arch_env, "KG_POSTGRES_PASSWORD")["name"] == "darwin-brain-kg-postgres"
        assert arch_names.index("KG_POSTGRES_PASSWORD") < arch_names.index("KG_POSTGRES_URL")
        assert "postgresql://darwin:" in arch_env["KG_POSTGRES_URL"]["value"]
        assert _role_secrets(rendered) == []

        pg_env = _env_map(pg)
        for forbidden in ROLE_ENV_NAMES:
            assert forbidden not in pg_env
        assert _projected_roles_volume(pg) == (None, None)

    def test_t1_stage1_external_postgres_host_in_archivist_kg_pg_env_matches_brain(self, helm):
        rendered = helm.render(
            "archivistWorker.enabled=true",
            "postgres.enabled=false",
            "postgres.host=ext-pg.example.internal",
            "knowledgeGraph.enabled=true",
        )
        brain_url = _env_map(rendered.deployment("-brain"))["KG_POSTGRES_URL"]["value"]
        arch_url = _env_map(rendered.deployment("-archivist"))["KG_POSTGRES_URL"]["value"]
        assert "@ext-pg.example.internal:5432/" in brain_url
        assert arch_url == brain_url

    def test_t1_set_string_false_flags_not_treated_as_truthy(self):
        # --set-string archive.roles.enabled=false keeps Stage 1 (no role Secrets, owner user)
        proc1, docs1 = _run_helm_raw(
            "archivistWorker.enabled=true",
            set_string_args=("archive.roles.enabled=false", "archive.roles.createSecrets=true"),
        )
        assert proc1.returncode == 0, proc1.stderr
        m1 = HelmManifests(docs1)
        assert _role_secrets(m1) == []
        assert _env_map(m1.deployment("-brain"))["ARCHIVE_PG_USER"]["value"] == "darwin"

        # --set-string archive.roles.createSecrets=false with enabled=true requires existingSecret (not truthy!)
        proc2, _ = _run_helm_raw(
            "archivistWorker.enabled=true",
            "archive.roles.enabled=true",
            set_string_args=("archive.roles.createSecrets=false",),
        )
        assert proc2.returncode != 0
        assert "existingSecret is required" in proc2.stderr

    def test_t1_whitespace_postgres_host_falls_back_to_incluster_service(self):
        proc, docs = _run_helm_raw(
            "archivistWorker.enabled=true",
            "knowledgeGraph.enabled=true",
            set_string_args=("postgres.host=   ",),
        )
        assert proc.returncode == 0, proc.stderr
        m = HelmManifests(docs)
        arch_env = _env_map(m.deployment("-archivist"))
        assert arch_env["ARCHIVE_PG_HOST"]["value"] == "darwin-brain-kg-postgres"
        assert "@darwin-brain-kg-postgres:5432/" in arch_env["KG_POSTGRES_URL"]["value"]

    def test_t1_no_dead_archive_pg_env_callers_in_templates(self):
        dead_re = re.compile(r'include\s+"darwin\.archivePgEnv"')
        hits: list[str] = []
        for tpl in (HELM_DIR / "templates").rglob("*"):
            if tpl.is_file() and dead_re.search(tpl.read_text()):
                hits.append(str(tpl.relative_to(REPO_ROOT)))
        assert hits == [], f"Dead helper darwin.archivePgEnv still referenced: {hits}"


# --------------------------------------------------------------------------- T-2: Stage 2 dev createSecrets=true
@requires_helm
class TestT2Stage2DevCreateSecrets:
    """Given archive.roles.enabled=true and createSecrets=true, 3 distinct Secrets and per-role splits render."""

    def test_t2_renders_three_distinct_non_empty_dev_role_secrets(self, helm):
        values = yaml.safe_load((HELM_DIR / "values.yaml").read_text())
        owner_default_pw = str(values["postgres"]["password"])
        rendered = helm.render(*STAGE2_DEV_ARGS, "postgres.createSecret=true")

        owner_sec = rendered.find("Secret", "darwin-brain-kg-postgres")
        rw_sec = rendered.find("Secret", "darwin-brain-archive-rw")
        ro_sec = rendered.find("Secret", "darwin-brain-archive-ro")
        kg_sec = rendered.find("Secret", "darwin-brain-kg-rw")
        assert rw_sec is not None and ro_sec is not None and kg_sec is not None

        pws = {
            "rw": _secret_password(rw_sec),
            "ro": _secret_password(ro_sec),
            "kgRw": _secret_password(kg_sec),
        }
        assert all(pws.values())
        assert len(set(pws.values())) == 3
        owner_pw = _secret_password(owner_sec) if owner_sec else owner_default_pw
        for role_key, pw in pws.items():
            assert pw != owner_default_pw, f"{role_key} matches default postgres.password"
            assert pw != owner_pw, f"{role_key} matches owner Secret password"

    def test_t2_partial_existing_secret_override_skips_only_that_secret(self, helm):
        rendered = helm.render(*STAGE2_DEV_ARGS, "archive.roles.rw.existingSecret=ext-rw")
        names = {d["metadata"]["name"] for d in _role_secrets(rendered)}
        assert names == {"darwin-brain-archive-ro", "darwin-brain-kg-rw"}
        arch_env = _env_map(rendered.deployment("-archivist"))
        assert _secret_key_ref(arch_env, "ARCHIVE_PG_PASSWORD")["name"] == "ext-rw"
        _, vol = _projected_roles_volume(rendered.deployment("-kg-postgres"))
        assert vol is not None
        assert {s["secret"]["name"] for s in vol["projected"]["sources"]} == {
            "ext-rw",
            "darwin-brain-archive-ro",
            "darwin-brain-kg-rw",
        }

    def test_t2_brain_receives_only_archive_ro_secret(self, helm):
        rendered = helm.render(*STAGE2_DEV_ARGS)
        brain = rendered.deployment("-brain")
        env = _env_map(brain)
        assert env["ARCHIVE_PG_USER"]["value"] == "darwin_archive_ro"
        assert _secret_key_ref(env, "ARCHIVE_PG_PASSWORD") == {
            "name": "darwin-brain-archive-ro",
            "key": "password",
        }
        refs = _referenced_secret_names(brain)
        assert "darwin-brain-archive-rw" not in refs
        assert "darwin-brain-kg-rw" not in refs

    def test_t2_archivist_uses_rw_and_discrete_kg_env_with_zero_owner_secret_ref(self, helm):
        rendered = helm.render(*STAGE2_DEV_ARGS)
        archivist = rendered.deployment("-archivist")
        env = _env_map(archivist)
        assert env["ARCHIVE_PG_USER"]["value"] == "darwin_archive_rw"
        assert _secret_key_ref(env, "ARCHIVE_PG_PASSWORD") == {
            "name": "darwin-brain-archive-rw",
            "key": "password",
        }
        assert env["KG_POSTGRES_HOST"]["value"] == "darwin-brain-kg-postgres"
        assert str(env["KG_POSTGRES_PORT"]["value"]) == "5432"
        assert env["KG_POSTGRES_DB"]["value"] == "knowledge_graph"
        assert env["KG_POSTGRES_USER"]["value"] == "darwin_kg_rw"
        assert _secret_key_ref(env, "KG_POSTGRES_PASSWORD") == {
            "name": "darwin-brain-kg-rw",
            "key": "password",
        }
        assert "KG_POSTGRES_URL" not in env
        refs = _referenced_secret_names(archivist)
        assert "darwin-brain-kg-postgres" not in refs
        assert "darwin-brain-archive-ro" not in refs

    def test_t2_kg_postgres_mounts_optional_0444_projected_role_secrets_without_env_passwords(self, helm):
        rendered = helm.render(*STAGE2_DEV_ARGS)
        pg = rendered.deployment("-kg-postgres")
        env = _env_map(pg)
        assert env["PG_ROLES_SECRET_DIR"]["value"] == ROLES_MOUNT_PATH
        assert env["ARCHIVE_RW_USER"]["value"] == "darwin_archive_rw"
        assert env["ARCHIVE_RO_USER"]["value"] == "darwin_archive_ro"
        assert env["KG_RW_USER"]["value"] == "darwin_kg_rw"
        for forbidden in FORBIDDEN_PG_PASSWORD_ENVS:
            assert forbidden not in env

        role_secret_names = {"darwin-brain-archive-rw", "darwin-brain-archive-ro", "darwin-brain-kg-rw"}
        for entry in env.values():
            ref = (entry.get("valueFrom") or {}).get("secretKeyRef") or {}
            assert ref.get("name") not in role_secret_names

        mount, vol = _projected_roles_volume(pg)
        assert mount is not None and vol is not None
        assert mount.get("readOnly") is True
        projected = vol.get("projected") or {}
        assert projected.get("defaultMode") == 292
        sources = projected.get("sources") or []
        assert len(sources) == 3
        mapped = {}
        for src in sources:
            sec = src["secret"]
            assert sec.get("optional") is True
            items = sec.get("items") or []
            assert len(items) == 1 and items[0].get("key") == "password"
            mapped[items[0]["path"]] = sec["name"]
        assert mapped == {
            "archive-rw/password": "darwin-brain-archive-rw",
            "archive-ro/password": "darwin-brain-archive-ro",
            "kg-rw/password": "darwin-brain-kg-rw",
        }


# --------------------------------------------------------------------------- T-3: Stage 2 prod existingSecret
@requires_helm
class TestT3Stage2ProdExistingSecrets:
    """Given existingSecret refs with createSecrets=false, zero role Secrets render (KG on and off)."""

    def test_t3_prod_kg_enabled_renders_zero_role_secrets_and_wires_three_refs(self, helm):
        rendered = helm.render(*STAGE2_PROD_ARGS)
        assert _role_secrets(rendered) == []
        for ext_name in ("ext-archive-rw", "ext-archive-ro", "ext-kg-rw"):
            assert not any(d.get("metadata", {}).get("name") == ext_name for d in _all_secrets(rendered))

        assert _secret_key_ref(_env_map(rendered.deployment("-brain")), "ARCHIVE_PG_PASSWORD")["name"] == "ext-archive-ro"
        arch = rendered.deployment("-archivist")
        arch_env = _env_map(arch)
        assert _secret_key_ref(arch_env, "ARCHIVE_PG_PASSWORD")["name"] == "ext-archive-rw"
        assert _secret_key_ref(arch_env, "KG_POSTGRES_PASSWORD")["name"] == "ext-kg-rw"
        assert "KG_POSTGRES_URL" not in arch_env
        assert "darwin-brain-kg-postgres" not in _referenced_secret_names(arch)

        _, vol = _projected_roles_volume(rendered.deployment("-kg-postgres"))
        assert vol is not None
        assert {s["secret"]["name"] for s in vol["projected"]["sources"]} == {
            "ext-archive-rw",
            "ext-archive-ro",
            "ext-kg-rw",
        }
        assert all(s["secret"].get("optional") is True for s in vol["projected"]["sources"])

    def test_t3_kg_disabled_omits_kg_rw_secret_env_and_mount(self, helm):
        prod_no_kg = helm.render(
            "archivistWorker.enabled=true",
            "knowledgeGraph.enabled=false",
            "postgres.enabled=true",
            "archive.roles.enabled=true",
            "archive.roles.createSecrets=false",
            "archive.roles.rw.existingSecret=ext-archive-rw",
            "archive.roles.ro.existingSecret=ext-archive-ro",
        )
        assert _role_secrets(prod_no_kg) == []
        pg = prod_no_kg.deployment("-kg-postgres")
        assert "KG_RW_USER" not in _env_map(pg)
        _, vol = _projected_roles_volume(pg)
        sources = vol["projected"]["sources"]
        assert {s["secret"]["items"][0]["path"] for s in sources} == {"archive-rw/password", "archive-ro/password"}
        assert all(s["secret"].get("optional") is True for s in sources)
        assert not any(k.startswith("KG_POSTGRES_") for k in _env_map(prod_no_kg.deployment("-archivist")))

        dev_no_kg = helm.render(
            "archivistWorker.enabled=true",
            "knowledgeGraph.enabled=false",
            "postgres.enabled=true",
            "archive.roles.enabled=true",
            "archive.roles.createSecrets=true",
        )
        assert {d["metadata"]["name"] for d in _role_secrets(dev_no_kg)} == {
            "darwin-brain-archive-rw",
            "darwin-brain-archive-ro",
        }

    def test_t3_external_pg_brain_kg_host_falls_back_to_postgres_host(self, helm):
        rendered = helm.render(
            "archivistWorker.enabled=true",
            "postgres.enabled=false",
            "postgres.host=ext-pg.example.internal",
            "knowledgeGraph.enabled=true",
            "archive.roles.enabled=true",
            "archive.roles.createSecrets=false",
            "archive.roles.rw.existingSecret=ext-archive-rw",
            "archive.roles.ro.existingSecret=ext-archive-ro",
            "archive.roles.kgRw.existingSecret=ext-kg-rw",
        )
        brain_url = _env_map(rendered.deployment("-brain"))["KG_POSTGRES_URL"]["value"]
        assert "ext-pg.example.internal" in brain_url and "-kg-postgres" not in brain_url
        arch_env = _env_map(rendered.deployment("-archivist"))
        assert arch_env["KG_POSTGRES_HOST"]["value"] == "ext-pg.example.internal"
        assert "KG_POSTGRES_URL" not in arch_env


# --------------------------------------------------------------------------- T-4: Fail-closed validateArchiveRoles
@requires_helm
class TestT4ValidateArchiveRolesFailClosed:
    """Given invalid archive.roles configuration, helm template MUST fail closed with exact guard text."""

    @staticmethod
    def _assert_fails(
        helm: HelmRenderDriver,
        *extra_args: str,
        expected_substr: str,
        set_string_args: tuple[str, ...] = (),
    ) -> str:
        proc, _ = (
            _run_helm_raw(*extra_args, set_string_args=set_string_args)
            if set_string_args
            else helm.run(*extra_args)
        )
        assert proc.returncode != 0, f"Expected helm template to fail for args={extra_args} str={set_string_args}"
        assert expected_substr in proc.stderr, (
            f"Expected {expected_substr!r} in stderr for args={extra_args}; got:\n{proc.stderr}"
        )
        return proc.stderr

    def test_t4_non_map_archive_roles_fails_cleanly(self, helm):
        self._assert_fails(helm, "archive.roles=true", expected_substr="archive.roles must be a mapping")

    def test_t4_no_pg_backend_guard_fails(self, helm):
        self._assert_fails(
            helm,
            "postgres.enabled=false",
            "knowledgeGraph.enabled=false",
            "postgres.host=",
            "archive.roles.enabled=true",
            expected_substr="requires postgres.enabled=true, knowledgeGraph.enabled=true, or non-empty postgres.host",
        )

    @pytest.mark.parametrize(
        "extra_args,expected",
        [
            (("archive.database=DARWIN_IAM",), "collides with"),
            (("knowledgeGraph.database=darwin_events",), "collides with"),
            (("knowledgeGraph.database=DARWIN_IAM",), "collides with"),
            (("postgres.iamDatabase=postgres",), "cannot use system database"),
            (("archive.database=template0",), "cannot use system database"),
            (("knowledgeGraph.database=template1",), "cannot use system database"),
        ],
    )
    def test_t4_duplicate_or_system_database_names_fail(self, helm, extra_args, expected):
        self._assert_fails(helm, *STAGE2_PROD_ARGS, *extra_args, expected_substr=expected)

    @pytest.mark.parametrize(
        "omit_key",
        [
            "archive.roles.rw.existingSecret=",
            "archive.roles.ro.existingSecret=",
            "archive.roles.kgRw.existingSecret=",
        ],
    )
    def test_t4_missing_existing_secret_fails(self, helm, omit_key):
        self._assert_fails(helm, *STAGE2_PROD_ARGS, omit_key, expected_substr="existingSecret is required")

    @pytest.mark.parametrize("role_key", ["rw", "ro", "kgRw"])
    @pytest.mark.parametrize(
        "bad_user",
        ["darwin", "postgres", "public", "pg_monitor", "DARWIN", "PG_READ_ALL_DATA"],
    )
    def test_t4_reserved_or_owner_role_name_fails(self, helm, role_key, bad_user):
        self._assert_fails(
            helm,
            *STAGE2_PROD_ARGS,
            f"archive.roles.{role_key}.user={bad_user}",
            expected_substr="is reserved or matches owner role",
        )

    @pytest.mark.parametrize("bad_user", ["bad;drop", "1starts_digit", "has-hyphen", "a" * 64])
    def test_t4_invalid_role_name_regex_fails(self, helm, bad_user):
        self._assert_fails(
            helm,
            *STAGE2_PROD_ARGS,
            f"archive.roles.rw.user={bad_user}",
            expected_substr="is invalid: must match",
        )

    @pytest.mark.parametrize(
        "extra_args,expected",
        [
            (("archive.roles.rw.user=same_role", "archive.roles.ro.user=SAME_ROLE"), "duplicates archive.roles."),
            (("archive.roles.rw.user=same_role", "archive.roles.kgRw.user=SAME_ROLE"), "duplicates archive.roles."),
            (("archive.roles.ro.user=same_role", "archive.roles.kgRw.user=same_role"), "duplicates archive.roles."),
            (("knowledgeGraph.enabled=false", "archive.roles.kgRw.user=bad;drop"), "is invalid: must match"),
            (("knowledgeGraph.enabled=false", "archive.roles.kgRw.user=darwin"), "is reserved or matches owner role"),
            (
                ("knowledgeGraph.enabled=false", "archive.roles.rw.user=same_role", "archive.roles.kgRw.user=SAME_ROLE"),
                "duplicates archive.roles.",
            ),
        ],
    )
    def test_t4_duplicate_and_kgrw_user_validated_even_when_kg_disabled(self, helm, extra_args, expected):
        self._assert_fails(helm, *STAGE2_PROD_ARGS, *extra_args, expected_substr=expected)

    @pytest.mark.parametrize(
        "extra_args,expected",
        [
            (("archive.roles.rw.existingSecret=darwin-brain-kg-postgres",), "collides with owner postgres Secret"),
            (("archive.roles.ro.existingSecret=darwin-brain-kg-postgres",), "collides with owner postgres Secret"),
            (("archive.roles.kgRw.existingSecret=darwin-brain-kg-postgres",), "collides with owner postgres Secret"),
            (("postgres.existingSecret=shared-pg", "archive.roles.rw.existingSecret=shared-pg"), "collides with owner postgres Secret"),
            (("postgres.existingSecret= shared-pg ", "archive.roles.rw.existingSecret=shared-pg"), "collides with owner postgres Secret"),
            (("archive.roles.rw.existingSecret=same-sec", "archive.roles.ro.existingSecret=same-sec"), "duplicates archive.roles."),
            (("archive.roles.rw.existingSecret= same-sec ", "archive.roles.ro.existingSecret=same-sec"), "duplicates archive.roles."),
            (("archive.roles.rw.existingSecret=same-sec", "archive.roles.kgRw.existingSecret=same-sec"), "duplicates archive.roles."),
            (("archive.roles.ro.existingSecret=same-sec", "archive.roles.kgRw.existingSecret=same-sec"), "duplicates archive.roles."),
        ],
    )
    def test_t4_resolved_secret_collisions_fail_including_whitespace_padded(self, helm, extra_args, expected):
        self._assert_fails(helm, *STAGE2_PROD_ARGS, *extra_args, expected_substr=expected)

    @pytest.mark.parametrize(
        "extra_args",
        [
            ("archive.roles.rw.password=leaked",),
            ("archive.roles.ro.password=leaked",),
            ("archive.roles.kgRw.password=leaked",),
            ("knowledgeGraph.enabled=false", "archive.roles.kgRw.password=leaked"),
            ("archive.roles.rw.password=false",),
            ("archive.roles.ro.password=0",),
        ],
    )
    def test_t4_plaintext_and_falsy_password_rejected_when_create_secrets_false(self, helm, extra_args):
        self._assert_fails(
            helm,
            *STAGE2_PROD_ARGS,
            *extra_args,
            expected_substr="password must be empty when createSecrets=false or existingSecret is set",
        )

    def test_t4_whitespace_only_password_rejected_when_create_secrets_true(self, helm):
        self._assert_fails(
            helm,
            *STAGE2_DEV_ARGS,
            set_string_args=("archive.roles.rw.password=   ",),
            expected_substr="password must not be whitespace-only",
        )

    @pytest.mark.parametrize(
        "extra_args",
        [
            ("archive.roles.rw.existingSecret=ext-rw", "archive.roles.rw.password=leaked"),
            ("archive.roles.ro.existingSecret=ext-ro", "archive.roles.ro.password=leaked"),
            ("archive.roles.kgRw.existingSecret=ext-kg", "archive.roles.kgRw.password=leaked"),
            ("knowledgeGraph.enabled=false", "archive.roles.kgRw.existingSecret=ext-kg", "archive.roles.kgRw.password=leaked"),
        ],
    )
    def test_t4_plaintext_password_rejected_when_existing_secret_set(self, helm, extra_args):
        self._assert_fails(
            helm,
            *STAGE2_DEV_ARGS,
            *extra_args,
            expected_substr="password must be empty when createSecrets=false or existingSecret is set",
        )

    def test_t4_explicit_knowledge_graph_url_rejected_when_roles_enabled(self, helm):
        for base in (STAGE2_PROD_ARGS, STAGE2_DEV_ARGS):
            self._assert_fails(
                helm,
                *base,
                "knowledgeGraph.url=postgresql://darwin:secret@ext:5432/knowledge_graph",
                expected_substr="forbids knowledgeGraph.url",
            )

    @pytest.mark.parametrize("pg_enabled", ["true", "false"])
    def test_t4_create_secrets_true_with_external_postgres_host_fails(self, helm, pg_enabled):
        self._assert_fails(
            helm,
            *STAGE2_DEV_ARGS,
            f"postgres.enabled={pg_enabled}",
            "postgres.host=ext-pg.example.internal",
            expected_substr="existingSecret is required",
        )
