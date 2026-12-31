// BlackBoard/ui/src/__tests__/sidebarMenus.test.ts
// @ai-rules:
// 1. [Constraint]: Pure testing utilities
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import * as apiClient from '../api/client';
import {
  agentMenuItems,
  eventMenuItems,
  hhMenuItems,
  jiraMissionMenuItems,
  kargoStageMenuItems,
  formatHeadhunterLabel,
  getHeadhunterItemKey,
  isGitHubTodo,
  isGitHubIssue,
} from '../components/ops/sidebarMenus';
import type { AgentRegistryEntry, JiraMission, KargoStageStatus } from '../api/types';
import type { HeadhunterTodo } from '../api/client';

const originalClipboard = Object.getOwnPropertyDescriptor(navigator, 'clipboard');

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  vi.unstubAllGlobals();
  // Tests install a fake navigator.clipboard via Object.assign; put jsdom's original back.
  if (originalClipboard) Object.defineProperty(navigator, 'clipboard', originalClipboard);
  else delete (navigator as unknown as Record<string, unknown>).clipboard;
});

describe('agentMenuItems', () => {
  it('returns focus and info items', () => {
    const setHotspot = vi.fn();
    const items = agentMenuItems('architect', undefined, setHotspot);
    expect(items.length).toBeGreaterThanOrEqual(3);
    expect(items[0].id).toBe('focus');
    items[0].onClick();
    expect(setHotspot).toHaveBeenCalledWith('architect');
  });

  it('copies agent ID via clipboard', () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    const reg = { agent_id: 'a-123', role: 'architect', busy: false } as AgentRegistryEntry;
    const items = agentMenuItems('architect', reg, vi.fn());
    expect(items.find(i => i.id === 'info')).toBeUndefined();
    const copyItem = items.find(i => i.id === 'copy');
    copyItem?.onClick();
    expect(writeText).toHaveBeenCalledWith('a-123');
  });

  it('includes Agent Info item and invokes onShowInfo when provided', () => {
    const onShowInfo = vi.fn();
    const reg = { agent_id: 'a-456', role: 'architect', busy: false } as AgentRegistryEntry;
    const items = agentMenuItems('architect', reg, vi.fn(), onShowInfo);
    const infoItem = items.find(i => i.id === 'info');
    expect(infoItem).toBeDefined();
    infoItem?.onClick();
    expect(onShowInfo).toHaveBeenCalledWith('architect', reg);
  });
});

describe('eventMenuItems', () => {
  const buildEventMenu = eventMenuItems as unknown as (
    evt: { id: string; status: string; source: string; evidence?: unknown; approval_requested_sha?: string | null },
    selectEvent: (id: string) => void,
    onClosed?: () => void,
    onError?: (err: unknown) => void,
  ) => ReturnType<typeof eventMenuItems>;

  it('includes MR link when source is headhunter with gitlab_context', () => {
    const selectEvent = vi.fn();
    const evt = {
      id: 'evt-1', status: 'active', source: 'headhunter',
      evidence: { gitlab_context: { target_url: 'https://gitlab.com/mr/1' } },
    };
    const items = buildEventMenu(evt, selectEvent);
    const mrItem = items.find(i => i.id === 'open-mr');
    expect(mrItem).toBeDefined();
    expect(mrItem?.label).toBe('Open MR in GitLab');
  });

  it('excludes MR link for non-headhunter events', () => {
    const evt = { id: 'evt-2', status: 'active', source: 'chat' };
    const items = buildEventMenu(evt, vi.fn());
    const mrItem = items.find(i => i.id === 'open-mr');
    expect(mrItem).toBeUndefined();
  });

  // T-5: Event menu GitHub PR context
  it('includes PR link when source is headhunter with github_context (T-5)', () => {
    const evt = {
      id: 'evt-gh-pr',
      status: 'active',
      source: 'headhunter',
      evidence: { github_context: { pr_url: 'https://github.com/o/r/pull/1' } },
    };
    const items = buildEventMenu(evt, vi.fn());
    const prItem = items.find(i => i.id === 'open-mr');
    expect(prItem).toBeDefined();
    expect(prItem?.label).toBe('Open PR in GitHub');
  });

  // T-6: Event menu GitHub Issue context
  it('includes Issue link when source is headhunter with github_issue_context (T-6)', () => {
    const evt = {
      id: 'evt-gh-issue',
      status: 'active',
      source: 'headhunter',
      evidence: { github_issue_context: { html_url: 'https://github.com/o/r/issues/2' } },
    };
    const items = buildEventMenu(evt, vi.fn());
    const issueItem = items.find(i => i.id === 'open-mr');
    expect(issueItem).toBeDefined();
    expect(issueItem?.label).toBe('Open Issue in GitHub');
  });

  it('identifies GitHub issue when evidence has target_url with /issues/', () => {
    const evt = {
      id: 'evt-gh-issues-url',
      status: 'active',
      source: 'headhunter',
      evidence: { target_url: 'https://github.com/o/r/issues/42' },
    };
    const items = buildEventMenu(evt, vi.fn());
    const issueItem = items.find(i => i.id === 'open-mr');
    expect(issueItem).toBeDefined();
    expect(issueItem?.label).toBe('Open Issue in GitHub');
  });

  it('removes Approve Plan and Reject Plan from eventMenuItems for multi-option UI', () => {
    const evt = { id: 'evt-wait', status: 'waiting_approval', source: 'chat' };
    const items = buildEventMenu(evt, vi.fn());
    expect(items.find(i => i.id === 'approve')).toBeUndefined();
    expect(items.find(i => i.id === 'reject')).toBeUndefined();
    expect(items.find(i => i.label === 'Approve Plan')).toBeUndefined();
    expect(items.find(i => i.label === 'Reject Plan')).toBeUndefined();
  });

  it('omits Force Close when onRequestClose is absent (no silent closeEvent fallback)', () => {
    const closeSpy = vi.spyOn(apiClient, 'closeEvent');
    const evt = { id: 'evt-fc-1', status: 'active', source: 'chat' };
    const items = eventMenuItems(evt, vi.fn());
    expect(items.find(i => i.id === 'stop')).toBeUndefined();
    expect(closeSpy).not.toHaveBeenCalled();
  });

  it('routes Force Close through onRequestClose and honors disableMutating without calling closeEvent', () => {
    const closeSpy = vi.spyOn(apiClient, 'closeEvent');
    const onRequestClose = vi.fn();
    const evt = { id: 'evt-fc-2', status: 'active', source: 'chat' };
    const items = eventMenuItems(evt, vi.fn(), undefined, undefined, onRequestClose);
    const stopItem = items.find(i => i.id === 'stop');
    expect(stopItem).toBeDefined();
    expect(stopItem?.disabled).toBeFalsy();
    stopItem?.onClick();
    expect(onRequestClose).toHaveBeenCalledWith('evt-fc-2');
    expect(closeSpy).not.toHaveBeenCalled();

    onRequestClose.mockClear();
    const disabledItems = eventMenuItems(evt, vi.fn(), undefined, undefined, onRequestClose, { disableMutating: true });
    const disabledStop = disabledItems.find(i => i.id === 'stop');
    expect(disabledStop?.disabled).toBe(true);
    disabledStop?.onClick();
    expect(onRequestClose).not.toHaveBeenCalled();
  });

  it('omits javascript: mr URLs in eventMenuItems', () => {
    const evt = {
      id: 'evt-xss-mr',
      status: 'active',
      source: 'headhunter',
      evidence: { gitlab_context: { target_url: 'javascript:alert(1)' } },
    };
    const items = eventMenuItems(evt, vi.fn());
    expect(items.find(i => i.id === 'open-mr')).toBeUndefined();
    expect(items.find(i => i.id === 'copy-mr')).toBeUndefined();
  });
});

describe('eventMenuItems label precedence and URL validation', () => {
  const buildEventMenu = eventMenuItems as unknown as (
    evt: { id: string; status: string; source: string; evidence?: unknown },
    selectEvent: (id: string) => void,
  ) => ReturnType<typeof eventMenuItems>;
  const labelFor = (evidence: Record<string, unknown>, source = 'headhunter') => {
    const items = buildEventMenu({ id: 'e', status: 'active', source, evidence }, vi.fn());
    return items.find(i => i.id === 'open-mr')?.label;
  };

  it('labels a GitLab issue URL as MR in GitLab, never GitHub', () => {
    expect(labelFor({ gitlab_context: { target_url: 'https://gitlab.com/g/p/-/issues/5' } })).toBe('Open MR in GitLab');
    expect(labelFor({ target_url: 'https://gitlab.com/g/p/-/issues/5' })).toBe('Open MR in GitLab');
  });

  it('labels a GitLab MR with an empty github_context as MR in GitLab', () => {
    expect(labelFor({
      gitlab_context: { target_url: 'https://gitlab.com/g/p/-/merge_requests/9' },
      github_context: {},
    })).toBe('Open MR in GitLab');
    expect(labelFor({ github_context: {}, target_url: 'https://gitlab.com/g/p/-/merge_requests/9' })).toBe('Open MR in GitLab');
  });

  it('labels github_issue_context.html_url as Issue even when the path has no /issues/', () => {
    expect(labelFor({ github_issue_context: { html_url: 'https://github.com/o/r/discussions/3' } })).toBe('Open Issue in GitHub');
  });

  it('labels github_context.pr_url as PR even when the path has /issues/', () => {
    expect(labelFor({ github_context: { pr_url: 'https://github.com/o/r/issues/3' } })).toBe('Open PR in GitHub');
  });

  it('prefers gitlab_context over github contexts when both carry a URL', () => {
    expect(labelFor({
      gitlab_context: { target_url: 'https://gitlab.com/g/p/-/merge_requests/1' },
      github_issue_context: { html_url: 'https://github.com/o/r/issues/2' },
    })).toBe('Open MR in GitLab');
  });

  it('inspects generic target_url only on verified github.com hosts', () => {
    expect(labelFor({ target_url: 'https://github.com/o/r/pull/8' })).toBe('Open PR in GitHub');
    expect(labelFor({ target_url: 'https://github.com/o/r/issues/8' })).toBe('Open Issue in GitHub');
    expect(labelFor({ target_url: 'https://notgithub.com/o/r/pull/8' })).toBe('Open MR in GitLab');
    expect(labelFor({ target_url: 'https://gitlab.com/org/github.com-mirror/-/issues/1' })).toBe('Open MR in GitLab');
    expect(labelFor({ target_url: 'https://github.com.evil.example/o/r/issues/1' })).toBe('Open MR in GitLab');
  });

  it('does not treat /issues/ appearing outside the third path segment as a GitHub issue', () => {
    expect(labelFor({ target_url: 'https://github.com/o/issues/pull/1' })).toBe('Open PR in GitHub');
  });
});

describe('isGitHubTodo', () => {
  it('returns true when platform is explicitly "github"', () => {
    expect(isGitHubTodo({ platform: 'github' } as HeadhunterTodo)).toBe(true);
  });

  it('returns true when pr_number or issue_number is present', () => {
    expect(isGitHubTodo({ pr_number: 10 } as HeadhunterTodo)).toBe(true);
    expect(isGitHubTodo({ issue_number: 20 } as HeadhunterTodo)).toBe(true);
  });

  it('returns true when target_url includes github.com', () => {
    expect(isGitHubTodo({ target_url: 'https://github.com/org/repo/pull/1' } as HeadhunterTodo)).toBe(true);
  });

  it('returns false when platform is "gitlab" or gitlab indicators', () => {
    expect(isGitHubTodo({ platform: 'gitlab', mr_iid: 1 } as HeadhunterTodo)).toBe(false);
    expect(isGitHubTodo({ target_url: 'https://gitlab.com/org/repo/-/merge_requests/1' } as HeadhunterTodo)).toBe(false);
    expect(isGitHubTodo({} as HeadhunterTodo)).toBe(false);
  });
});

describe('isGitHubTodo / isGitHubIssue edge cases', () => {
  const t = (o: Partial<HeadhunterTodo>) => o as HeadhunterTodo;

  it('does not match lookalike hosts or github.com in a non-host position', () => {
    expect(isGitHubTodo(t({ target_url: 'https://notgithub.com/x' }))).toBe(false);
    expect(isGitHubTodo(t({ target_url: 'https://github.com.evil.example/x' }))).toBe(false);
    expect(isGitHubTodo(t({ target_url: 'https://gitlab.com/org/github.com-mirror/-/merge_requests/1' }))).toBe(false);
    expect(isGitHubTodo(t({ target_url: 'not a url github.com' }))).toBe(false);
    expect(isGitHubTodo(t({ target_url: 'javascript://github.com/%0Aalert(1)' }))).toBe(false);
  });

  it('accepts www.github.com and is case-insensitive on the host', () => {
    expect(isGitHubTodo(t({ target_url: 'https://www.github.com/o/r/pull/1' }))).toBe(true);
    expect(isGitHubTodo(t({ target_url: 'https://GitHub.com/o/r/pull/1' }))).toBe(true);
  });

  it('explicit platform wins over URL and numbers', () => {
    expect(isGitHubTodo(t({ platform: 'gitlab', pr_number: 1, target_url: 'https://github.com/o/r/pull/1' }))).toBe(false);
    expect(isGitHubTodo(t({ platform: 'github', mr_iid: 1, target_url: 'https://gitlab.com/g/p/-/merge_requests/1' }))).toBe(true);
  });

  it('with platform unset and both mr_iid and pr_number, mr_iid (GitLab) wins deterministically', () => {
    expect(isGitHubTodo(t({ mr_iid: 1, pr_number: 2 }))).toBe(false);
    expect(isGitHubTodo(t({ mr_iid: 1, pr_number: 2, target_url: 'https://github.com/o/r/pull/2' }))).toBe(true);
  });

  it('classifies github.com/o/issues/pull/1 as a PR, not an issue', () => {
    expect(isGitHubIssue(t({ target_url: 'https://github.com/o/issues/pull/1' }))).toBe(false);
    expect(isGitHubIssue(t({ target_url: 'https://github.com/o/r/issues/1' }))).toBe(true);
  });

  it('rejects issue URLs on lookalike hosts and gitlab issue URLs', () => {
    expect(isGitHubIssue(t({ target_url: 'https://notgithub.com/o/r/issues/1' }))).toBe(false);
    expect(isGitHubIssue(t({ target_url: 'https://gitlab.com/org/github.com-mirror/-/issues/1' }))).toBe(false);
  });

  it('treats a PR number as a PR even if issue_number is also present', () => {
    expect(isGitHubIssue(t({ platform: 'github', pr_number: 5, issue_number: 5 }))).toBe(false);
  });
});

describe('isGitHubIssue', () => {
  it('returns true when issue_number is set on github item', () => {
    expect(isGitHubIssue({ platform: 'github', issue_number: 42 } as HeadhunterTodo)).toBe(true);
    expect(isGitHubIssue({ issue_number: 42 } as HeadhunterTodo)).toBe(true);
  });

  it('returns true when target_url contains /issues/ on github item', () => {
    expect(isGitHubIssue({ target_url: 'https://github.com/org/repo/issues/42' } as HeadhunterTodo)).toBe(true);
  });

  it('returns false for github PRs', () => {
    expect(isGitHubIssue({ platform: 'github', pr_number: 42, target_url: 'https://github.com/org/repo/pull/42' } as HeadhunterTodo)).toBe(false);
  });

  it('returns false for gitlab items', () => {
    expect(isGitHubIssue({ platform: 'gitlab', mr_iid: 42, target_url: 'https://gitlab.com/org/repo/-/issues/42' } as HeadhunterTodo)).toBe(false);
  });
});

describe('hhMenuItems', () => {
  // Existing test preserved
  it('returns open and copy items using safeOpen', () => {
    vi.stubGlobal('open', vi.fn());
    const todo = { todo_id: 1, target_url: 'https://gitlab.com/mr/5', mr_iid: 5, mr_title: 'test', action: 'merge', pipeline_status: 'success' } as unknown as HeadhunterTodo;
    const items = hhMenuItems(todo);
    expect(items[0].id).toBe('open');
    expect(items.find(i => i.id === 'copy')).toBeDefined();
  });

  // T-1: GitLab MR context menu formatting
  it('formats GitLab MR context menu correctly (T-1)', () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    const todo = {
      todo_id: 1,
      target_url: 'https://gitlab.com/mr/1',
      mr_iid: 10,
    } as unknown as HeadhunterTodo;
    const items = hhMenuItems(todo);
    expect(items[0].label).toBe('Open MR in GitLab');
    const copyItem = items.find(i => i.id === 'copy');
    expect(copyItem).toBeDefined();
    expect(copyItem?.label).toBe('Copy MR URL');
    copyItem?.onClick();
    expect(writeText).toHaveBeenCalledWith('https://gitlab.com/mr/1');
  });

  // T-2: GitHub PR context menu formatting
  it('formats GitHub PR context menu correctly (T-2)', () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    const todo = {
      platform: 'github',
      pr_number: 101,
      target_url: 'https://github.com/o/r/pull/101',
    } as unknown as HeadhunterTodo;
    const items = hhMenuItems(todo);
    expect(items[0].label).toBe('Open PR in GitHub');
    const copyItem = items.find(i => i.id === 'copy');
    expect(copyItem).toBeDefined();
    expect(copyItem?.label).toBe('Copy PR URL');
    copyItem?.onClick();
    expect(writeText).toHaveBeenCalledWith('https://github.com/o/r/pull/101');
  });

  // T-3: GitHub Issue context menu formatting
  it('formats GitHub Issue context menu correctly (T-3)', () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    const todo = {
      platform: 'github',
      issue_number: 202,
      target_url: 'https://github.com/o/r/issues/202',
    } as unknown as HeadhunterTodo;
    const items = hhMenuItems(todo);
    expect(items[0].label).toBe('Open Issue in GitHub');
    const copyItem = items.find(i => i.id === 'copy');
    expect(copyItem).toBeDefined();
    expect(copyItem?.label).toBe('Copy Issue URL');
    copyItem?.onClick();
    expect(writeText).toHaveBeenCalledWith('https://github.com/o/r/issues/202');
  });

  // T-4: Safe external URL opening
  it('calls safeOpen with target_url when opening external item (T-4)', () => {
    const openMock = vi.fn();
    vi.stubGlobal('open', openMock);
    const todo = {
      platform: 'github',
      pr_number: 101,
      target_url: 'https://github.com/o/r/pull/101',
    } as unknown as HeadhunterTodo;
    const items = hhMenuItems(todo);
    items[0].onClick();
    expect(openMock).toHaveBeenCalledWith('https://github.com/o/r/pull/101', '_blank', 'noopener,noreferrer');
  });

  it('handles clipboard write failure gracefully', async () => {
    const rejection = Promise.reject(new Error('Permission denied'));
    const catchSpy = vi.spyOn(rejection, 'catch');
    const writeText = vi.fn().mockReturnValue(rejection);
    Object.assign(navigator, { clipboard: { writeText } });
    const unhandled: unknown[] = [];
    const onUnhandled = (reason: unknown) => { unhandled.push(reason); };
    process.on('unhandledRejection', onUnhandled);
    try {
      const todo = {
        platform: 'github',
        pr_number: 101,
        target_url: 'https://github.com/o/r/pull/101',
      } as unknown as HeadhunterTodo;
      const copyItem = hhMenuItems(todo).find(i => i.id === 'copy');
      expect(() => copyItem?.onClick()).not.toThrow();
      // Flush the rejected promise's microtasks + a macrotask so a leaked rejection would surface.
      await Promise.resolve();
      await new Promise(resolve => setTimeout(resolve, 0));
      expect(writeText).toHaveBeenCalledWith('https://github.com/o/r/pull/101');
      expect(catchSpy).toHaveBeenCalledTimes(1);
      expect(unhandled).toEqual([]);
    } finally {
      process.off('unhandledRejection', onUnhandled);
    }
  });

  it('does not throw when navigator.clipboard is unavailable', () => {
    delete (navigator as unknown as Record<string, unknown>).clipboard;
    const todo = { platform: 'github', pr_number: 1, target_url: 'https://github.com/o/r/pull/1' } as unknown as HeadhunterTodo;
    const copyItem = hhMenuItems(todo).find(i => i.id === 'copy');
    expect(() => copyItem?.onClick()).not.toThrow();
  });
});

describe('formatHeadhunterLabel', () => {
  // T-7: Sidebar label formatting (GitHub PR)
  it('formats GitHub PR correctly without "!undefined" (T-7)', () => {
    const todo = {
      platform: 'github',
      pr_number: 55,
      pr_title: 'fix something',
    } as unknown as HeadhunterTodo;
    const label = formatHeadhunterLabel(todo);
    expect(label).toBe('#55 fix something');
    expect(label).not.toContain('!undefined');
  });

  // T-8: Sidebar label formatting (GitHub Issue)
  it('formats GitHub Issue correctly (T-8)', () => {
    const todo = {
      platform: 'github',
      issue_number: 77,
      issue_title: 'bug report',
    } as unknown as HeadhunterTodo;
    const label = formatHeadhunterLabel(todo);
    expect(label).toBe('#77 bug report');
    expect(label).not.toContain('!undefined');
  });

  // T-9: Sidebar label fallback (missing title/number)
  it('provides "Queued Item" fallback when title and number are missing (T-9)', () => {
    const todo = {
      platform: 'github',
    } as unknown as HeadhunterTodo;
    const label = formatHeadhunterLabel(todo);
    expect(label).toBe('Queued Item');
    expect(label).not.toContain('!undefined');
  });

  it('never renders a bare "#" or "!" when the number is missing', () => {
    expect(formatHeadhunterLabel({ platform: 'github', pr_title: 'only title' } as unknown as HeadhunterTodo)).toBe('only title');
    expect(formatHeadhunterLabel({ mr_title: 'gl title' } as unknown as HeadhunterTodo)).toBe('gl title');
    expect(formatHeadhunterLabel({ mr_title: '' } as unknown as HeadhunterTodo)).toBe('Queued Item');
  });

  it('keeps the full title with { truncate: false }', () => {
    const title = 'x'.repeat(50);
    const todo = { platform: 'github', pr_number: 1, pr_title: title } as unknown as HeadhunterTodo;
    expect(formatHeadhunterLabel(todo)).toBe(`#1 ${'x'.repeat(30)}`);
    expect(formatHeadhunterLabel(todo, { truncate: false })).toBe(`#1 ${title}`);
  });

  it('formats GitLab MR correctly with "!" prefix', () => {
    const todo = {
      mr_iid: 12,
      mr_title: 'add feature',
    } as unknown as HeadhunterTodo;
    const label = formatHeadhunterLabel(todo);
    expect(label).toBe('!12 add feature');
  });

  it('truncates titles containing emoji surrogate pairs code-point safely', () => {
    const emojiTitle = '🚀'.repeat(40);
    const todo = {
      platform: 'github',
      pr_number: 10,
      pr_title: emojiTitle,
    } as unknown as HeadhunterTodo;
    const label = formatHeadhunterLabel(todo);
    expect(label).toBe(`#10 ${'🚀'.repeat(30)}`);
  });

  it('does not include a trailing space when title is empty', () => {
    const ghTodo = {
      platform: 'github',
      pr_number: 10,
      pr_title: '',
    } as unknown as HeadhunterTodo;
    expect(formatHeadhunterLabel(ghTodo)).toBe('#10');

    const glTodo = {
      mr_iid: 20,
      mr_title: '',
    } as unknown as HeadhunterTodo;
    expect(formatHeadhunterLabel(glTodo)).toBe('!20');
  });
});

describe('getHeadhunterItemKey', () => {
  // T-10: Composite key collision prevention
  it('produces distinct composite keys for GitHub items without todo_id (T-10)', () => {
    const todo1 = {
      platform: 'github',
      pr_number: 1,
      project_path: 'o/r',
    } as unknown as HeadhunterTodo;
    const todo2 = {
      platform: 'github',
      pr_number: 2,
      project_path: 'o/r',
    } as unknown as HeadhunterTodo;
    const key1 = getHeadhunterItemKey(todo1, 0);
    const key2 = getHeadhunterItemKey(todo2, 1);
    expect(key1).toBe('gh-1-o/r');
    expect(key2).toBe('gh-2-o/r');
    expect(key1).not.toBe(key2);
  });

  it('is independent of list index when an item number is present', () => {
    const gh = { platform: 'github', issue_number: 7, project_path: 'o/r' } as unknown as HeadhunterTodo;
    expect(getHeadhunterItemKey(gh, 0)).toBe(getHeadhunterItemKey(gh, 5));
    const gl = { mr_iid: 3, project_path: 'g/p' } as unknown as HeadhunterTodo;
    expect(getHeadhunterItemKey(gl, 0)).toBe('gl-3-g/p');
    expect(getHeadhunterItemKey(gl, 9)).toBe('gl-3-g/p');
  });

  it('uses gh-/gl- prefixes by platform', () => {
    expect(getHeadhunterItemKey({ platform: 'github', pr_number: 4, project_path: 'o/r' } as unknown as HeadhunterTodo, 0)).toMatch(/^gh-/);
    expect(getHeadhunterItemKey({ platform: 'gitlab', mr_iid: 4, project_path: 'g/p' } as unknown as HeadhunterTodo, 0)).toMatch(/^gl-/);
  });

  it('falls back to the index only when no item number exists', () => {
    const noNum = { platform: 'github', project_path: 'o/r' } as unknown as HeadhunterTodo;
    expect(getHeadhunterItemKey(noNum, 2)).toBe('gh-o/r-2');
    expect(getHeadhunterItemKey(noNum, 3)).toBe('gh-o/r-3');
  });

  it('preserves numeric todo_id when present', () => {
    const todo = {
      todo_id: 99,
      mr_iid: 42,
    } as unknown as HeadhunterTodo;
    expect(getHeadhunterItemKey(todo, 0)).toBe(99);
  });
});

describe('kargoStageMenuItems', () => {
  const baseStage: KargoStageStatus = {
    project: 'proj', stage: 'stage-1', promotion: 'promo-1',
    phase: 'Failed', message: '', failed_step: 'verify', service: 'svc', mr_url: '',
  };

  it('omits create-event when onRequestCreateEvent is absent', () => {
    const items = kargoStageMenuItems(baseStage, true);
    expect(items.find(i => i.id === 'create-event')).toBeUndefined();
  });

  it('includes create-event item invoking onRequestCreateEvent when connected', () => {
    const onReq = vi.fn();
    const items = kargoStageMenuItems(baseStage, true, onReq);
    const createItem = items.find(i => i.id === 'create-event');
    expect(createItem).toBeDefined();
    expect(createItem?.disabled).toBe(false);
    createItem?.onClick();
    expect(onReq).toHaveBeenCalledWith(baseStage);
  });

  it('disables create-event when connected is false', () => {
    const items = kargoStageMenuItems(baseStage, false, vi.fn());
    expect(items.find(i => i.id === 'create-event')?.disabled).toBe(true);
  });

  it('includes MR link only when mr_url is valid http(s)', () => {
    const stage: KargoStageStatus = { ...baseStage, mr_url: 'https://gitlab.com/mr/99' };
    expect(kargoStageMenuItems(stage, true).find(i => i.id === 'open-mr')).toBeDefined();

    const unsafeStage: KargoStageStatus = { ...baseStage, mr_url: 'javascript:alert(1)' };
    expect(kargoStageMenuItems(unsafeStage, true).find(i => i.id === 'open-mr')).toBeUndefined();
  });
});

describe('hhMenuItems operator controls (T-16)', () => {
  it('Given a GitLab MR todo and operator handlers, When hhMenuItems builds context items, Then Promote/Dismiss/Requeue call corresponding handlers with platform, project_path/repo, item_number, is_issue', () => {
    const handlers = {
      promote: vi.fn(),
      dismiss: vi.fn(),
      requeue: vi.fn(),
    };
    const glTodo = {
      todo_id: 10,
      platform: 'gitlab',
      action: 'queued',
      priority: 1,
      mr_iid: 42,
      mr_title: 'Fix TLS',
      project_path: 'cnv/release-app',
      author: 'dev',
      created_at: '2026-11-22T10:00:00Z',
      target_url: 'https://gitlab.com/cnv/release-app/-/merge_requests/42',
    } as HeadhunterTodo;

    const items = (hhMenuItems as unknown as (t: HeadhunterTodo, h: typeof handlers) => ReturnType<typeof hhMenuItems>)(glTodo, handlers);
    const promote = items.find(i => /promote/i.test(i.label) || i.id === 'promote');
    const dismiss = items.find(i => /dismiss/i.test(i.label) || i.id === 'dismiss');
    const requeue = items.find(i => /requeue/i.test(i.label) || i.id === 'requeue');

    expect(promote).toBeDefined();
    expect(dismiss).toBeDefined();
    expect(requeue).toBeDefined();

    promote?.onClick();
    expect(handlers.promote).toHaveBeenCalledWith(expect.objectContaining({
      platform: 'gitlab',
      item_number: 42,
      is_issue: false,
    }));
    const promoteArg = handlers.promote.mock.calls[0][0] as Record<string, unknown>;
    expect(promoteArg.project_path ?? promoteArg.repo).toBe('cnv/release-app');

    dismiss?.onClick();
    expect(handlers.dismiss).toHaveBeenCalledWith(expect.objectContaining({
      platform: 'gitlab',
      item_number: 42,
      is_issue: false,
    }));

    requeue?.onClick();
    expect(handlers.requeue).toHaveBeenCalledWith(expect.objectContaining({
      platform: 'gitlab',
      item_number: 42,
      is_issue: false,
    }));
  });

  it('Given a GitHub Issue todo and operator handlers, When Promote/Dismiss/Requeue are clicked, Then is_issue is true and platform is github', () => {
    const handlers = {
      promote: vi.fn(),
      dismiss: vi.fn(),
      requeue: vi.fn(),
    };
    const ghIssueTodo = {
      platform: 'github',
      action: 'queued',
      priority: 1,
      issue_number: 88,
      issue_title: 'Investigate flake',
      project_path: 'org/repo',
      author: 'reporter',
      created_at: '2026-11-22T10:00:00Z',
      target_url: 'https://github.com/org/repo/issues/88',
    } as HeadhunterTodo;

    const items = (hhMenuItems as unknown as (t: HeadhunterTodo, h: typeof handlers) => ReturnType<typeof hhMenuItems>)(ghIssueTodo, handlers);
    const promote = items.find(i => /promote/i.test(i.label) || i.id === 'promote');
    const dismiss = items.find(i => /dismiss/i.test(i.label) || i.id === 'dismiss');
    const requeue = items.find(i => /requeue/i.test(i.label) || i.id === 'requeue');

    expect(promote).toBeDefined();
    expect(dismiss).toBeDefined();
    expect(requeue).toBeDefined();

    promote?.onClick();
    expect(handlers.promote).toHaveBeenCalledWith(expect.objectContaining({
      platform: 'github',
      item_number: 88,
      is_issue: true,
    }));
    const promoteArg = handlers.promote.mock.calls[0][0] as Record<string, unknown>;
    expect(promoteArg.project_path ?? promoteArg.repo).toBe('org/repo');

    dismiss?.onClick();
    expect(handlers.dismiss).toHaveBeenCalledWith(expect.objectContaining({
      platform: 'github',
      item_number: 88,
      is_issue: true,
    }));

    requeue?.onClick();
    expect(handlers.requeue).toHaveBeenCalledWith(expect.objectContaining({
      platform: 'github',
      item_number: 88,
      is_issue: true,
    }));
  });

  it('includes project_id in target when todo.project_id is populated', () => {
    const handlers = { promote: vi.fn(), dismiss: vi.fn(), requeue: vi.fn() };
    const glTodo = {
      todo_id: 11,
      platform: 'gitlab',
      action: 'queued',
      priority: 1,
      mr_iid: 7,
      project_path: 'cnv/release-app',
      project_id: 1234,
      author: 'dev',
      created_at: '2026-11-22T10:00:00Z',
      target_url: 'https://gitlab.com/cnv/release-app/-/merge_requests/7',
    } as HeadhunterTodo;

    const items = hhMenuItems(glTodo, handlers);
    items.find(i => i.id === 'promote')?.onClick();
    expect(handlers.promote).toHaveBeenCalledWith({
      platform: 'gitlab',
      project_path: 'cnv/release-app',
      project_id: 1234,
      item_number: 7,
      is_issue: false,
    });
  });

  it.each(['new', 'active', 'deferred', 'waiting_approval'])(
    'hides Promote, Requeue, and Dismiss when todo.status is %s',
    (status) => {
      const handlers = { promote: vi.fn(), dismiss: vi.fn(), requeue: vi.fn() };
      const activeTodo = {
        todo_id: 12,
        platform: 'gitlab',
        action: status,
        status,
        priority: 1,
        mr_iid: 19,
        project_path: 'cnv/release-app',
        author: 'dev',
        created_at: '2026-11-22T10:00:00Z',
        target_url: 'https://gitlab.com/cnv/release-app/-/merge_requests/19',
      } as HeadhunterTodo;

      const items = hhMenuItems(activeTodo, handlers);
      expect(items.find(i => i.id === 'promote')).toBeUndefined();
      expect(items.find(i => i.id === 'requeue')).toBeUndefined();
      expect(items.find(i => i.id === 'dismiss')).toBeUndefined();
    },
  );

  it('sets disabled: true on Promote, Requeue, and Dismiss when handlers.disabled is true', () => {
    const handlers = { promote: vi.fn(), dismiss: vi.fn(), requeue: vi.fn(), disabled: true };
    const queuedTodo = {
      platform: 'github',
      action: 'queued',
      status: 'queued',
      priority: 1,
      pr_number: 5,
      project_path: 'org/repo',
      author: 'dev',
      created_at: '2026-11-22T10:00:00Z',
      target_url: 'https://github.com/org/repo/pull/5',
    } as HeadhunterTodo;

    const items = hhMenuItems(queuedTodo, handlers);
    expect(items.find(i => i.id === 'promote')?.disabled).toBe(true);
    expect(items.find(i => i.id === 'requeue')?.disabled).toBe(true);
    expect(items.find(i => i.id === 'dismiss')?.disabled).toBe(true);
  });

  it.each(['', 'javascript:alert(1)', '//evil.com/phish', '/relative/path'])(
    'omits open item when target_url is non-http(s) (%j)',
    (target_url) => {
      const todo = {
        platform: 'github',
        action: 'queued',
        priority: 1,
        pr_number: 5,
        project_path: 'org/repo',
        author: 'dev',
        created_at: '2026-11-22T10:00:00Z',
        target_url,
      } as HeadhunterTodo;

      const items = hhMenuItems(todo);
      expect(items.find(i => i.id === 'open')).toBeUndefined();
      expect(items.find(i => i.id === 'copy')).toBeDefined();
    },
  );
});

describe('HeadhunterQueuePanel removal guard (T-16)', () => {
  it('Given orphaned HeadhunterQueuePanel is removed in Slice 2C, When scanning ui/src, Then HeadhunterQueuePanel.tsx/test.tsx do not exist and zero references remain', () => {
    const uiSrcDir = path.resolve(__dirname, '..');
    expect(fs.existsSync(path.join(uiSrcDir, 'components', 'HeadhunterQueuePanel.tsx'))).toBe(false);
    expect(fs.existsSync(path.join(uiSrcDir, '__tests__', 'HeadhunterQueuePanel.test.tsx'))).toBe(false);

    const matches: string[] = [];
    const walk = (dir: string) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          walk(full);
        } else if (/\.(ts|tsx)$/.test(entry.name) && full !== path.join(uiSrcDir, '__tests__', 'sidebarMenus.test.ts')) {
          const text = fs.readFileSync(full, 'utf8');
          if (/\bHeadhunterQueuePanel\b/.test(text)) {
            matches.push(path.relative(uiSrcDir, full));
          }
        }
      }
    };
    walk(uiSrcDir);
    expect(matches).toEqual([]);
  });
});

describe('dispatchOpsError 409 mapping', () => {
  it('dispatches darwin:opsError with kind === closed for 409 status', () => {
    const dispatchSpy = vi.spyOn(window, 'dispatchEvent');
    const err = new apiClient.ApiError(409, 'Conflict', '/queue/evt-1/close', 'Already closed');
    apiClient.dispatchOpsError(err, 'evt-1');
    expect(dispatchSpy).toHaveBeenCalledTimes(1);
    const ev = dispatchSpy.mock.calls[0][0] as CustomEvent;
    expect(ev.type).toBe('darwin:opsError');
    expect(ev.detail).toEqual({ eventId: 'evt-1', kind: 'closed', message: 'Already closed' });
  });
});

describe('eventMenuItems Jira context (T-15)', () => {
  it('includes Open in Jira and Copy URL when jira_context.issue_url is valid http(s)', () => {
    const openMock = vi.fn();
    vi.stubGlobal('open', openMock);
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });

    const evt = {
      id: 'evt-jira-1',
      status: 'active',
      source: 'headhunter',
      subject_type: 'jira',
      evidence: {
        jira_context: {
          issue_key: 'PROJ-123',
          issue_url: 'https://jira.example.com/browse/PROJ-123',
        },
      },
    };
    const items = eventMenuItems(evt, vi.fn());
    const openItem = items.find(i => i.label === 'Open in Jira');
    const copyItem = items.find(i => i.label === 'Copy URL');

    expect(openItem).toBeDefined();
    expect(copyItem).toBeDefined();

    openItem?.onClick();
    expect(openMock).toHaveBeenCalledWith('https://jira.example.com/browse/PROJ-123', '_blank', 'noopener,noreferrer');

    copyItem?.onClick();
    expect(writeText).toHaveBeenCalledWith('https://jira.example.com/browse/PROJ-123');
  });

  it('omits Open in Jira when jira_context.issue_url is non-http(s)', () => {
    const evt = {
      id: 'evt-jira-xss',
      status: 'active',
      source: 'headhunter',
      subject_type: 'jira',
      evidence: {
        jira_context: {
          issue_key: 'PROJ-124',
          issue_url: 'javascript:alert(1)',
        },
      },
    };
    const items = eventMenuItems(evt, vi.fn());
    expect(items.find(i => i.label === 'Open in Jira')).toBeUndefined();
  });
});

describe('jiraMissionMenuItems Open Event & phase-aware disabled guards (T-14)', () => {
  const makeMission = (over: Partial<JiraMission> & { phase: string; event_id?: string | null }): JiraMission => ({
    key: 'PROJ-123',
    summary: 'Fix worker leak',
    status: 'Planning',
    priority: 'High',
    labels: ['darwin'],
    issue_url: 'https://jira.example.com/browse/PROJ-123',
    analysis: '# Plan',
    ...over,
  } as JiraMission);

  const buildMenu = (
    mission: JiraMission,
    actions: { approve: ReturnType<typeof vi.fn>; reanalyze: ReturnType<typeof vi.fn>; dismiss: ReturnType<typeof vi.fn>; retry: ReturnType<typeof vi.fn>; isPending?: boolean },
    selectEvent?: ReturnType<typeof vi.fn>,
  ) =>
    (jiraMissionMenuItems as unknown as (
      m: JiraMission,
      openContentTile: (title: string, content: string) => void,
      a: typeof actions,
      sel?: (id: string) => void,
    ) => ReturnType<typeof jiraMissionMenuItems>)(mission, vi.fn(), actions, selectEvent);

  const makeActions = (isPending = false) => ({
    approve: vi.fn(),
    reanalyze: vi.fn(),
    dismiss: vi.fn(),
    retry: vi.fn(),
    isPending,
  });

  it('includes Open Event calling selectEvent when mission.event_id is present', () => {
    const selectEvent = vi.fn();
    const items = buildMenu(makeMission({ phase: 'executing', event_id: 'evt-jira-9' }), makeActions(), selectEvent);
    const openEvt = items.find(i => i.label === 'Open Event' || i.id === 'open-event');
    expect(openEvt).toBeDefined();
    expect(openEvt?.disabled).toBeFalsy();
    openEvt?.onClick();
    expect(selectEvent).toHaveBeenCalledWith('evt-jira-9');
  });

  it('omits or disables Open Event when mission.event_id is null', () => {
    const items = buildMenu(makeMission({ phase: 'analyzed', event_id: null }), makeActions(), vi.fn());
    const openEvt = items.find(i => i.label === 'Open Event' || i.id === 'open-event');
    expect(!openEvt || Boolean(openEvt.disabled)).toBe(true);
  });

  it('disables Open Event when phase is stalled and close_reason is event_missing even with event_id', () => {
    const items = buildMenu(
      makeMission({ phase: 'stalled', close_reason: 'event_missing', event_id: 'evt-missing-9' }),
      makeActions(),
      vi.fn(),
    );
    const openEvt = items.find(i => i.label === 'Open Event' || i.id === 'open-event');
    expect(openEvt).toBeDefined();
    expect(openEvt?.disabled).toBe(true);
  });

  const phaseMatrix: Array<{
    phase: string;
    approve: boolean;
    reanalyze: boolean;
    retry: boolean;
    dismiss: boolean;
  }> = [
    { phase: 'pending_analysis', approve: false, reanalyze: true, retry: false, dismiss: true },
    { phase: 'reanalyze_requested', approve: false, reanalyze: false, retry: false, dismiss: true },
    { phase: 'analyzed', approve: true, reanalyze: true, retry: false, dismiss: true },
    { phase: 'queued_wip', approve: false, reanalyze: false, retry: false, dismiss: true },
    { phase: 'waiting_approval', approve: false, reanalyze: false, retry: false, dismiss: false },
    { phase: 'executing', approve: false, reanalyze: false, retry: false, dismiss: false },
    { phase: 'stalled', approve: false, reanalyze: false, retry: true, dismiss: true },
  ];

  it.each(phaseMatrix)(
    'enforces phase guards for $phase (approve=$approve, reanalyze=$reanalyze, retry=$retry, dismiss=$dismiss)',
    ({ phase, approve, reanalyze, retry, dismiss }) => {
      const items = buildMenu(makeMission({ phase, event_id: phase === 'executing' ? 'evt-1' : null }), makeActions(), vi.fn());
      expect(Boolean(items.find(i => i.id === 'approve')?.disabled)).toBe(!approve);
      expect(Boolean(items.find(i => i.id === 'reanalyze')?.disabled)).toBe(!reanalyze);
      expect(Boolean(items.find(i => i.id === 'retry')?.disabled)).toBe(!retry);
      expect(Boolean(items.find(i => i.id === 'dismiss')?.disabled)).toBe(!dismiss);
    },
  );

  it('disables all mutation items when isPending is true', () => {
    const items = buildMenu(makeMission({ phase: 'analyzed', event_id: null }), makeActions(true), vi.fn());
    for (const id of ['approve', 'reanalyze', 'retry', 'dismiss']) {
      expect(items.find(i => i.id === id)?.disabled).toBe(true);
    }
  });
});
