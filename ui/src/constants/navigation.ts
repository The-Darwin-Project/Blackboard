// BlackBoard/ui/src/constants/navigation.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; single canonical source for Ops nav pillars, base tabs, CommandPalette items, and IAM admin access.
// 2. [Pattern]: Inserts conditional /shifts immediately after /incidents by anchor ID (never magic numeric index).
import type { IamMeResponse } from '../api/types';
import type { CommandPaletteItem } from '../components/ui/CommandPalette';

export interface OpsNavTab {
  id: string;
  label: string;
}

export interface OpsPillarDef {
  key: string;
  label: string;
  ids: readonly string[];
}

export const OPS_PILLARS: ReadonlyArray<OpsPillarDef> = [
  { key: 'live', label: 'Live', ids: ['/', '/topology'] },
  { key: 'cortex', label: 'Cortex & Memory', ids: ['/cortex', '/memory', '/jarvis-memory'] },
  { key: 'history', label: 'History', ids: ['/reports', '/incidents', '/shifts'] },
  { key: 'telemetry', label: 'Telemetry', ids: ['/wip', '/flow/tokens', '/insights'] },
  { key: 'timekeeper', label: 'TimeKeeper', ids: ['/timekeeper'] },
];

export const OPS_BASE_TABS: ReadonlyArray<OpsNavTab> = [
  { id: '/', label: 'Streams' },
  { id: '/topology', label: 'Topology' },
  { id: '/cortex', label: 'Cortex' },
  { id: '/reports', label: 'Event History' },
  { id: '/incidents', label: 'Incidents' },
  { id: '/insights', label: 'Insights' },
  { id: '/wip', label: 'WIP' },
  { id: '/flow/tokens', label: 'Tokens' },
  { id: '/timekeeper', label: 'TimeKeeper' },
  { id: '/memory', label: 'Memory' },
  { id: '/jarvis-memory', label: 'JARVIS Memory' },
  { id: '/guide', label: 'Guide' },
];

const BASE_PALETTE_ITEMS: ReadonlyArray<CommandPaletteItem> = [
  { id: '/', label: 'Streams', group: 'Live', keywords: 'ops dashboard home' },
  { id: '/topology', label: 'Topology', group: 'Live', keywords: 'graph services map' },
  { id: '/cortex', label: 'Cortex', group: 'Cortex & Memory', keywords: 'neurons brain' },
  { id: '/memory', label: 'Memory', group: 'Cortex & Memory', keywords: 'lessons knowledge' },
  { id: '/jarvis-memory', label: 'JARVIS Memory', group: 'Cortex & Memory', keywords: 'handoff proposals' },
  { id: '/reports', label: 'Event History', group: 'History', keywords: 'reports archive' },
  { id: '/incidents', label: 'Incidents', group: 'History', keywords: 'alerts outages' },
  { id: '/wip', label: 'WIP', group: 'Telemetry', keywords: 'flow queue' },
  { id: '/flow/tokens', label: 'Tokens', group: 'Telemetry', keywords: 'cost usage tpm' },
  { id: '/insights', label: 'Insights', group: 'Telemetry', keywords: 'analytics' },
  { id: '/timekeeper', label: 'TimeKeeper', group: 'TimeKeeper', keywords: 'cron schedule' },
  { id: '/guide', label: 'Guide', group: 'General', keywords: 'docs help' },
  { id: '/workspace', label: 'Agent Workspace', group: 'General', keywords: 'ide chat pair' },
];

export function buildCommandPaletteItems(shiftsEnabled: boolean, showAdmin: boolean): CommandPaletteItem[] {
  const items = [...BASE_PALETTE_ITEMS];
  if (shiftsEnabled) {
    const incIdx = items.findIndex((it) => it.id === '/incidents');
    items.splice(incIdx >= 0 ? incIdx + 1 : items.length, 0, { id: '/shifts', label: 'Shifts', group: 'History', keywords: 'nightwatcher' });
  }
  if (showAdmin) {
    const wsIdx = items.findIndex((it) => it.id === '/workspace');
    items.splice(wsIdx >= 0 ? wsIdx : items.length, 0, { id: '/admin', label: 'Admin', group: 'General', keywords: 'iam users teams' });
  }
  return items;
}

export function deriveAdminAccess(iamMe?: IamMeResponse | null): {
  iamEnabled: boolean;
  canPollInbox: boolean;
  showAdminLink: boolean;
} {
  const iamEnabled = Boolean(iamMe?.iam_enabled);
  const canPollInbox = iamEnabled && Boolean(iamMe?.is_platform_admin || (iamMe?.managed_team_slugs?.length ?? 0) > 0);
  const showAdminLink = canPollInbox || (iamEnabled && Boolean(iamMe?.break_glass_eligible));
  return { iamEnabled, canPollInbox, showAdminLink };
}
