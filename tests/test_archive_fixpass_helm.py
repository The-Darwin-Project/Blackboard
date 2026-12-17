# BlackBoard/tests/test_archive_fixpass_helm.py
# @ai-rules:
# 1. [Pattern]: VMER-2983 H1, H6-AOF, D-1, C4-N6 -- Redis AOF + migration guard on the PVC,
#    safe-default and worker-on/read-on render checks (sealed archive_dsl drivers).
# 2. [Constraint]: Module name contains "helm" so `pytest -k helm` selects it; skips w/o helm.
# 3. [Gotcha]: AOF renders only under redis.persistence.enabled (no volume => `--save ""`).
from __future__ import annotations

import shutil

import pytest

from tests.archive_dsl import HelmManifests, HelmRenderDriver

pytestmark = pytest.mark.skipif(shutil.which("helm") is None, reason="helm binary not installed")

WORKER_ON = "archivistWorker.enabled=true"
READ_ON = "archive.readEnabled=true"


@pytest.fixture(scope="module")
def helm() -> HelmRenderDriver:
    return HelmRenderDriver()


def _redis_args(render: HelmManifests) -> list[str]:
    dep = render.deployment("-redis")
    assert dep is not None, "redis Deployment not rendered"
    return [str(a) for a in HelmManifests.container(dep).get("args", [])]


def _flag(args: list[str], name: str) -> str | None:
    return args[args.index(name) + 1] if name in args else None


class TestHelmRedisAof:
    """Given redis persistence, When rendered, Then RDB + everysec AOF share the PVC dir."""

    def test_helm_redis_persistent_render_enables_aof_and_keeps_rdb(self, helm):
        args = _redis_args(helm.render())
        assert _flag(args, "--appendonly") == "yes"
        assert _flag(args, "--appendfsync") == "everysec"
        assert _flag(args, "--save") == "3600 1"  # C4-N6: rare RDB, no 60s fork vs AOF rewrite
        assert _flag(args, "--dir") == "/var/lib/redis/data"

    def test_helm_redis_persistent_command_is_aof_migration_guard(self, helm):
        cmd = HelmManifests.container(helm.render().deployment("-redis"))["command"]
        assert cmd[:2] == ["/bin/sh", "-c"] and cmd[3] == "redis-aof-migrate"
        for marker in ("dump.rdb.pre-aof", "--appendonly no", "CONFIG SET appendonly yes",
                       "aof_rewrite_(in_progress|scheduled):0", "REDISCLI_AUTH",
                       'exec redis-server "$@"'):
            assert marker in cmd[2], marker
        assert "$(" not in cmd[2] and "$$" not in cmd[2] and " -a " not in cmd[2]

    def test_helm_redis_persistent_command_has_parity_and_auth_cleanup(self, helm):
        cmd = HelmManifests.container(helm.render().deployment("-redis"))["command"]
        script = cmd[2]
        for marker in (".aof_migrated_ok", "DBSIZE", "unset REDISCLI_AUTH"):
            assert marker in script, marker
        assert "$(" not in script and "$$" not in script and " -a " not in script

    def test_helm_redis_ephemeral_render_has_no_aof(self, helm):
        dep = helm.render("redis.persistence.enabled=false").deployment("-redis")
        args = [str(a) for a in HelmManifests.container(dep)["args"]]
        assert HelmManifests.container(dep)["command"] == ["redis-server"]
        assert "--appendonly" not in args and "--appendfsync" not in args
        assert _flag(args, "--save") == ""


class TestHelmArchiveSafeRenders:
    """Given archive toggles, When rendered, Then safe defaults and full-on render clean."""

    def test_helm_default_render_succeeds_without_worker(self, helm):
        render = helm.render()
        assert render.find("Deployment", "archivist") is None

    def test_helm_worker_on_read_on_renders_worker_and_read_path(self, helm):
        render = helm.render(WORKER_ON, READ_ON)
        assert render.find("Deployment", "archivist") is not None
        brain = render.deployment("-brain") or render.find("Deployment", "brain")
        assert brain is not None
        assert str(HelmManifests.env_value(brain, "ARCHIVE_READ_ENABLED")).lower() == "true"


class TestHelmWorkerImpliesRead:
    """Given read unset, When the worker toggles, Then ARCHIVE_READ_ENABLED follows it (H1)."""

    @pytest.mark.parametrize("set_args,expected", [
        ((WORKER_ON,), "true"),
        ((), "false"),
        (("archivistWorker.enabled=false", READ_ON), "true"),  # rollback keeps reads on
    ])
    def test_helm_brain_read_enabled_is_read_or_worker(self, helm, set_args, expected):
        brain = helm.render(*set_args).deployment("-brain")
        assert brain is not None
        assert str(HelmManifests.env_value(brain, "ARCHIVE_READ_ENABLED")).lower() == expected

    def test_helm_archivist_env_read_enabled_matches_brain_when_read_unset(self, helm):
        render = helm.render(WORKER_ON)
        for dep in (render.deployment("-brain"), render.find("Deployment", "archivist")):
            assert dep is not None
            assert str(HelmManifests.env_value(dep, "ARCHIVE_READ_ENABLED")).lower() == "true"
