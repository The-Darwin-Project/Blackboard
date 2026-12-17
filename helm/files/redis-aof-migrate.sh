#!/bin/sh
# BlackBoard/helm/files/redis-aof-migrate.sh
# @ai-rules:
# 1. [Constraint]: Redis container entrypoint when persistence is on. Invoked as
#    `sh -c "<this>" redis-aof-migrate <redis-server args...>`; ends in `exec redis-server "$@"`.
# 2. [Pattern]: Pure POSIX sh (dash/ash/rhel9). Zero command subst, arithmetic subst, double-dollar, or test-a anywhere.
#    Boot #1 migrates dump.rdb to appendonlydir, verifies DBSIZE parity, writes .aof_migrated_ok after clean SHUTDOWN,
#    and retains dump.rdb.pre-aof. Boot #2+ deletes backup only when manifest and .aof_migrated_ok both exist.
# 3. [Gotcha]: Password only via REDISCLI_AUTH env (never argv). Unset REDISCLI_AUTH unconditionally before exec.
set -eu
DATA_DIR="${REDIS_DATA_DIR:-/var/lib/redis/data}"
PING_MAX="${AOF_PING_TIMEOUT_S:-300}"
REWRITE_MAX="${AOF_REWRITE_TIMEOUT_S:-300}"
SHUTDOWN_MAX="${AOF_SHUTDOWN_TIMEOUT_S:-30}"
if [ -n "${REDIS_PASSWORD:-}" ]; then
  export REDISCLI_AUTH="$REDIS_PASSWORD"
fi

RDB_KEYS_FILE="$DATA_DIR/.rdb_keys.tmp"
AOF_KEYS_FILE="$DATA_DIR/.aof_keys.tmp"
RDB_EXP_FILE="$DATA_DIR/.rdb_exp.tmp"
AOF_EXP_FILE="$DATA_DIR/.aof_exp.tmp"
INFO_FILE="$DATA_DIR/.aof_info.tmp"
PRE_AOF_TMP="$DATA_DIR/dump.rdb.pre-aof.tmp"
pid=""

cli() { redis-cli -h 127.0.0.1 "$@"; }
log() { echo "redis-aof-migrate: $*" >&2; }
has_manifest() { ls "$DATA_DIR"/appendonlydir/*.manifest >/dev/null 2>&1; }

cleanup_tmp() {
  rm -f "$RDB_KEYS_FILE" "$AOF_KEYS_FILE" "$RDB_EXP_FILE" "$AOF_EXP_FILE" "$INFO_FILE" "$PRE_AOF_TMP" 2>/dev/null || true
}

stop_bg() {
  if [ -n "$pid" ]; then
    if kill -0 "$pid" 2>/dev/null; then
      kill -TERM "$pid" 2>/dev/null || true
      t=""
      while [ "${#t}" -lt 3 ] && kill -0 "$pid" 2>/dev/null; do
        sleep 1
        t="${t}x"
      done
      if kill -0 "$pid" 2>/dev/null; then
        kill -KILL "$pid" 2>/dev/null || true
      fi
    fi
    wait "$pid" 2>/dev/null || true
  fi
}

abort_migration() {
  log "$1"
  stop_bg
  rm -rf "$DATA_DIR/appendonlydir" 2>/dev/null || true
  cleanup_tmp
  exit 1
}

if has_manifest && [ -f "$DATA_DIR/.aof_migrated_ok" ]; then
  rm -f "$DATA_DIR/dump.rdb.pre-aof" "$PRE_AOF_TMP" "$DATA_DIR/.aof_migrated_ok" \
    "$RDB_KEYS_FILE" "$AOF_KEYS_FILE" "$RDB_EXP_FILE" "$AOF_EXP_FILE"
elif [ -f "$DATA_DIR/dump.rdb" ] && ! has_manifest; then
  log "dump.rdb without AOF manifest: one-time RDB->AOF migration"
  rm -rf "$DATA_DIR/appendonlydir"
  cleanup_tmp
  if [ ! -f "$DATA_DIR/dump.rdb.pre-aof" ]; then
    cp "$DATA_DIR/dump.rdb" "$PRE_AOF_TMP"
    mv -f "$PRE_AOF_TMP" "$DATA_DIR/dump.rdb.pre-aof"
  fi
  trap 'cleanup_tmp' EXIT
  trap 'stop_bg; cleanup_tmp; exit 143' TERM INT
  redis-server "$@" --save "" --bind 127.0.0.1 --appendonly no &
  pid=$!

  w=""
  until cli PING 2>/dev/null | grep -q PONG; do
    kill -0 "$pid" 2>/dev/null || abort_migration "redis exited before PING"
    [ "${#w}" -lt "$PING_MAX" ] || abort_migration "PING timed out after ${PING_MAX}s"
    sleep 1
    w="${w}x"
  done

  cli DBSIZE | sed 's/^(integer) //' | tr -d '\r' > "$RDB_KEYS_FILE"
  cli INFO stats 2>/dev/null | tr -d '\r' | sed -n 's/^expired_keys://p' | head -n 1 > "$RDB_EXP_FILE" || true
  cli CONFIG SET appendonly yes >/dev/null || abort_migration "CONFIG SET appendonly yes failed"

  w=""
  while :; do
    kill -0 "$pid" 2>/dev/null || abort_migration "redis exited during AOF rewrite"
    cli INFO persistence | tr -d '\r' > "$INFO_FILE" || true
    if grep -qx 'aof_last_bgrewrite_status:err' "$INFO_FILE"; then
      abort_migration "AOF background rewrite failed"
    fi
    if has_manifest && grep -cE '^(aof_rewrite_(in_progress|scheduled):0|aof_last_bgrewrite_status:ok)$' "$INFO_FILE" | grep -qx 3; then
      break
    fi
    [ "${#w}" -lt "$REWRITE_MAX" ] || abort_migration "AOF rewrite timed out after ${REWRITE_MAX}s"
    sleep 1
    w="${w}x"
  done

  cli DBSIZE | sed 's/^(integer) //' | tr -d '\r' > "$AOF_KEYS_FILE"
  cli INFO stats 2>/dev/null | tr -d '\r' | sed -n 's/^expired_keys://p' | head -n 1 > "$AOF_EXP_FILE" || true
  exp_before=0
  if [ -r "$RDB_EXP_FILE" ] && read -r v < "$RDB_EXP_FILE" 2>/dev/null; then
    case "$v" in ''|*[!0-9]*) ;; *) exp_before=$v ;; esac
  fi
  exp_after=0
  if [ -r "$AOF_EXP_FILE" ] && read -r v < "$AOF_EXP_FILE" 2>/dev/null; then
    case "$v" in ''|*[!0-9]*) ;; *) exp_after=$v ;; esac
  fi
  awk -v exp_before="$exp_before" -v exp_after="$exp_after" '
    NR == FNR { pre_n++; pre = $0; next }
    { post_n++; post = $0 }
    END {
      if (pre_n != 1 || post_n != 1) exit 1
      if (pre !~ /^[0-9]+$/ || post !~ /^[0-9]+$/) exit 1
      delta = (exp_after + 0) - (exp_before + 0)
      if (delta < 0) delta = 0
      if ((post + delta) < (pre + 0)) exit 1
    }
  ' "$RDB_KEYS_FILE" "$AOF_KEYS_FILE" || abort_migration "DBSIZE parity check failed"
  cleanup_tmp

  log "AOF rewrite complete; restarting with appendonly yes"
  cli SHUTDOWN >/dev/null 2>&1 &
  shutdown_cli_pid=$!
  w=""
  while kill -0 "$pid" 2>/dev/null; do
    if [ "${#w}" -ge "$SHUTDOWN_MAX" ]; then
      kill -TERM "$shutdown_cli_pid" 2>/dev/null || true
      wait "$shutdown_cli_pid" 2>/dev/null || true
      abort_migration "SHUTDOWN timed out after ${SHUTDOWN_MAX}s"
    fi
    sleep 1
    w="${w}x"
  done
  wait "$shutdown_cli_pid" 2>/dev/null || true
  if ! wait "$pid"; then
    abort_migration "redis exited non-zero during SHUTDOWN"
  fi
  : > "$DATA_DIR/.aof_migrated_ok"
  trap - TERM INT EXIT
fi

unset REDISCLI_AUTH
exec redis-server "$@"
