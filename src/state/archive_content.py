# BlackBoard/src/state/archive_content.py
# @ai-rules:
# 1. [Pattern]: H6 stale-reject confirmation. An upsert that returns False (PG doc_version >= ours) is NOT
#    proof PG holds OUR content. Fetch the PG copy and compare canonical sha256 digests; only an exact
#    content match may confirm the warm TTL. Mismatch -> caller quarantines (fail-closed, no TTL).
# 2. [Pattern]: Both sides pass the same normalisation the PG write path applies (dedup_turn_images ->
#    sanitize_archive_payload -> restore_image_refs -> EventDocument -> model_dump(mode="json")) so
#    storage round-trips never cause false mismatches.
# 3. [Pattern]: 90d binary prune -- when the PG copy carries binary_pruned_at, BOTH sides are run through
#    strip_archived_binary_payloads(pruned_at=<PG value>) (the prune path's own transform), so a legitimately
#    pruned copy matches its unpruned warm original; non-binary content differences still mismatch.
# 4. [Constraint]: UNAVAILABLE raises ArchiveUnavailableError (transient); ABSENT after a stale-reject is a
#    non-transient RuntimeError. Never log document content -- event_id only.
from __future__ import annotations

import hashlib
import json
from typing import Any, Optional

from src.models import EventDocument
from src.state.archive_models import (ArchiveUnavailableError, ColdLookupStatus, dedup_turn_images,
                                      restore_image_refs, strip_archived_binary_payloads)
from src.state.archive_sanitize import sanitize_archive_payload


def canonical_digest(doc: Any, *, pruned_at: Optional[str] = None) -> str:
    """sha256 of the sorted-key JSON of the archive-normalised EventDocument.

    `pruned_at` (the PG copy's binary_pruned_at) normalises binary payloads out like the prune.
    """
    stored = sanitize_archive_payload(dedup_turn_images(doc))
    if pruned_at is not None:
        stored = strip_archived_binary_payloads(stored, pruned_at=pruned_at)
    normalised = EventDocument(**restore_image_refs(stored))
    payload = json.dumps(normalised.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


async def stored_copy_matches(repo: Any, event: EventDocument) -> bool:
    """True when the PG copy of `event.id` is content-identical to `event` (post stale-reject)."""
    result = await repo.get_event(event.id)
    if result.status == ColdLookupStatus.UNAVAILABLE:
        raise ArchiveUnavailableError(f"cold copy of {event.id} unavailable for content check")
    if result.status != ColdLookupStatus.FOUND or result.event is None:
        raise RuntimeError(f"PG upsert for {event.id} rejected but no stored copy found")
    pruned_at = getattr(result.event, "binary_pruned_at", None)
    return (canonical_digest(result.event, pruned_at=pruned_at)
            == canonical_digest(event, pruned_at=pruned_at))
