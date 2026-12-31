// BlackBoard/ui/src/components/timekeeper/scheduleTime.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; strict UTC-default ISO parser rejecting rollover dates and named zones.
const ISO_FIRE_AT_RE =
  /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,3}))?)?(Z|([+-])(\d{2}):?(\d{2}))?$/i;

export function parseFireAtEpoch(raw: string): number | null {
  const trimmed = raw.trim();
  const match = ISO_FIRE_AT_RE.exec(trimmed);
  if (!match) return null;

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const hour = Number(match[4]);
  const minute = Number(match[5]);
  const second = match[6] ? Number(match[6]) : 0;
  const msPart = match[7] ? Number(match[7].padEnd(3, '0')) : 0;
  const tzRaw = match[8];

  let tzNormalized = 'Z';
  if (tzRaw && tzRaw.toUpperCase() !== 'Z') {
    const sign = match[9];
    const offH = Number(match[10]);
    const offM = Number(match[11]);
    if (offH > 23 || offM > 59) return null;
    tzNormalized = `${sign}${match[10]}:${match[11]}`;
  }

  if (month < 1 || month > 12 || day < 1 || day > 31 || hour > 23 || minute > 59 || second > 59) {
    return null;
  }

  // Verify calendar components do not roll over (e.g., 2026-02-31 -> 2026-03-03).
  const calendarCheck = new Date(Date.UTC(year, month - 1, day, hour, minute, second, msPart));
  if (
    calendarCheck.getUTCFullYear() !== year ||
    calendarCheck.getUTCMonth() !== month - 1 ||
    calendarCheck.getUTCDate() !== day ||
    calendarCheck.getUTCHours() !== hour ||
    calendarCheck.getUTCMinutes() !== minute ||
    calendarCheck.getUTCSeconds() !== second ||
    calendarCheck.getUTCMilliseconds() !== msPart
  ) {
    return null;
  }

  const baseDate = trimmed.slice(0, match[8] ? trimmed.length - match[8].length : trimmed.length);
  const ms = Date.parse(`${baseDate}${tzNormalized}`);
  return Number.isFinite(ms) ? ms / 1000 : null;
}
