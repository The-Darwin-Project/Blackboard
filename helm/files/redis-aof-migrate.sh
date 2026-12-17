#!/bin/sh
# BlackBoard/helm/files/redis-aof-migrate.sh
# @ai-rules:
# 1. [Constraint]: Redis container entrypoint when persistence is on. Invoked as
#    `sh -c "<this>" redis-aof-migrate <redis-server args...>`; ends in `exec redis-server "$@"`.
# 2. [Pattern]: Review D-1. Redis 7 + --appendonly yes + dump.rdb w/o AOF manifest => starts EMPTY
#    and the next RDB save overwrites dump.rdb. One-time migration: back up dump.rdb, load it with
#    appendonly no, CONFIG SET appendonly yes, wait for the AOF rewrite, SHUTDOWN, exec with AOF on.
# 3. [Gotcha]: Password only via REDISCLI_AUTH env (never argv). No command substitution or doubled
#    dollars: kubelet rewrites dollar-paren VAR refs. Idempotent: crash => rerun on restart.
set -eu
DATA_DIR=/var/lib/redis/data
if [ -n "${REDIS_PASSWORD:-}" ]; then
  export REDISCLI_AUTH="$REDIS_PASSWORD"
fi

cli() { redis-cli -h 127.0.0.1 "$@"; }
log() { echo "redis-aof-migrate: $*" >&2; }
has_manifest() { ls "$DATA_DIR"/appendonlydir/*.manifest >/dev/null 2>&1; }
alive() { kill -0 "$pid" 2>/dev/null || { log "redis exited during migration"; exit 1; }; }
aof_ready() {
  has_manifest || return 1
  cli INFO persistence | tr -d '\r' \
    | grep -cE '^(aof_rewrite_(in_progress|scheduled):0|aof_last_bgrewrite_status:ok)$' \
    | grep -qx 3
}

if [ -f "$DATA_DIR/dump.rdb" ] && ! has_manifest; then
  log "dump.rdb without AOF manifest: one-time RDB->AOF migration"
  if [ ! -f "$DATA_DIR/dump.rdb.pre-aof" ]; then
    cp "$DATA_DIR/dump.rdb" "$DATA_DIR/dump.rdb.pre-aof"
  fi
  redis-server "$@" --appendonly no &
  pid=$!
  trap 'kill -TERM "$pid" 2>/dev/null; wait "$pid"; exit 143' TERM INT
  until cli PING 2>/dev/null | grep -q PONG; do alive; sleep 1; done
  cli CONFIG SET appendonly yes >/dev/null
  until aof_ready; do alive; sleep 1; done
  log "AOF rewrite complete; restarting with appendonly yes"
  cli SHUTDOWN >/dev/null 2>&1 || true
  wait "$pid" || true
  trap - TERM INT
fi
exec redis-server "$@"
