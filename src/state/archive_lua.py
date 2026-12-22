# BlackBoard/src/state/archive_lua.py
# @ai-rules:
# 1. [Constraint]: Every archive script MUST start with ALLOW_OOM_HEADER so cleanup (LREM/ZREM/EXPIRE/UNLINK) still
#    runs under maxmemory noeviction OOM; Redis >= 7.0 is required (worker self-tests at boot).
# 2. [Pattern]: CAS is fail-closed -- TTL is only applied when sha1hex(GET event) equals the sha1 of the exact raw
#    string the worker archived; nil/miss only drop the claimed id (LREM count=1) so re-queued entries survive.
# 3. [Gotcha]: Pure constants module -- no redis/asyncpg/src.agents imports; side effects only, callers must not
#    branch on return codes beyond logging.
"""Allow-OOM Lua scripts for the closed-event archive pipeline (VMER-2983)."""
from __future__ import annotations

ALLOW_OOM_HEADER = "#!lua flags=allow-oom\n"

# KEYS = [event, report, source_list, attempts]; ARGV = [expected_sha1, ttl_seconds, event_id]
CAS_TTL_SCRIPT = ALLOW_OOM_HEADER + """
local v = redis.call('GET', KEYS[1])
if not v then
    redis.call('LREM', KEYS[3], 1, ARGV[3])
    return -1
end
if redis.sha1hex(v) == ARGV[1] then
    redis.call('EXPIRE', KEYS[1], ARGV[2])
    if redis.call('EXISTS', KEYS[2]) == 1 then
        redis.call('EXPIRE', KEYS[2], ARGV[2])
    end
    redis.call('LREM', KEYS[3], 1, ARGV[3])
    redis.call('HDEL', KEYS[4], ARGV[3])
    return 1
end
redis.call('LREM', KEYS[3], 1, ARGV[3])
return 0
"""

# KEYS = [pending]; ARGV = [event_id] -- claim-time unpend so a racing Brain write re-enqueues.
CLAIM_SCRIPT = ALLOW_OOM_HEADER + """
return redis.call('ZREM', KEYS[1], ARGV[1])
"""

# KEYS = [attempts, dead, pending, source_list]; ARGV = [event_id, now]
QUARANTINE_SCRIPT = ALLOW_OOM_HEADER + """
redis.call('ZADD', KEYS[2], ARGV[2], ARGV[1])
redis.call('ZREM', KEYS[3], ARGV[1])
redis.call('LREM', KEYS[4], 1, ARGV[1])
redis.call('HDEL', KEYS[1], ARGV[1])
return 1
"""

# KEYS = [event, report, pending]; ARGV = [event_id] -- only archived (TTL-bearing) non-pending docs are freed.
RELIEF_SCRIPT = ALLOW_OOM_HEADER + """
if redis.call('TTL', KEYS[1]) > 0 and not redis.call('ZSCORE', KEYS[3], ARGV[1]) then
    redis.call('UNLINK', KEYS[1])
    if redis.call('TTL', KEYS[2]) > 0 then
        redis.call('UNLINK', KEYS[2])
    end
    return 1
end
return 0
"""

SELFTEST_SCRIPT = ALLOW_OOM_HEADER + "return 1\n"

# KEYS = [pending, queue]; ARGV = [now, event_id] -- coalesced archive enqueue.
LUA_COALESCE_ARCHIVE = ALLOW_OOM_HEADER + """
if redis.call('ZADD', KEYS[1], 'NX', ARGV[1], ARGV[2]) == 1 then
    redis.call('LPUSH', KEYS[2], ARGV[2])
end
return 1
"""
