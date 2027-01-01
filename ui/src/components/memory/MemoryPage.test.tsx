// BlackBoard/ui/src/components/memory/MemoryPage.test.tsx
// @ai-rules:
// 1. [Pattern]: Red-First ATDD specs for T-14a (Graph tab & ?tab=graph -> /cortex?view=nebulae),
//    T-14b (?tab= URL sync), and T-14c (View in Cortex card deep-links with stopPropagation).
// 2. [Constraint]: testSetup.ts only provides toBeInTheDocument/toBeDisabled/toHaveValue -- use
//    getAttribute('href') rather than toHaveAttribute. Always clear localStorage in beforeEach/afterEach.
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { MemoryRouter, Routes, Route, useLocation } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import React from 'react';
import MemoryPage from './MemoryPage';
import MemoriesView from './MemoriesView';
import LessonsView from './LessonsView';
import KnowledgeView from './KnowledgeView';

const mockMemories = [
  {
    id: 'mem-uuid-1',
    payload: {
      event_id: 'evt-123',
      service: 'kargo',
      symptom: 'Stage promotion stuck',
      root_cause: 'CRD timeout',
      fix_action: 'Restart controller',
      domain: 'complicated',
      outcome: 'resolved',
      corrected: false,
    },
  },
  {
    id: 'mem-uuid-2',
    payload: {
      service: 'argocd',
      symptom: 'Legacy unlinked memory',
      root_cause: 'Unknown',
      fix_action: 'Manual sync',
      domain: 'clear',
      outcome: 'resolved',
      corrected: false,
    },
  },
];

const mockLessons = [
  {
    id: 'les-uuid-99',
    payload: {
      lesson_id: 'les-uuid-99',
      title: 'Check cluster DNS before restarting pods',
      pattern: 'Verify CoreDNS endpoints first',
      anti_pattern: 'Blindly killing application pods',
      keywords: ['dns', 'coredns'],
      event_references: ['evt-123'],
      channel: 'experience',
      verification_count: 3,
      created_at: 1700000000,
    },
  },
];

const mockKnowledge = [
  {
    id: 'fact-uuid-77',
    payload: {
      knowledge_id: 'fact-uuid-77',
      topic: 'Kargo Ownership',
      fact: 'Owned by Release Engineering',
      scope: 'ownership',
      source: 'admin',
      confidence: 0.9,
      valid_until: null,
      created_at: 1700000000,
      updated_at: 1700000000,
    },
  },
];

let activeMemories = mockMemories;
let activeLessons = mockLessons;
let activeKnowledge = mockKnowledge;

const createLessonMock = { mutate: vi.fn(), reset: vi.fn(), isPending: false, isError: false };
const deleteLessonMock = { mutate: vi.fn(), reset: vi.fn(), isPending: false, isError: false };
const deleteKnowledgeMock = { mutate: vi.fn(), reset: vi.fn(), isPending: false, isError: false };

vi.mock('../../hooks/useMemory', () => ({
  useMemoriesScroll: () => ({
    data: { pages: [{ items: activeMemories, has_more: false, next_cursor: null }] },
    isLoading: false,
    isError: false,
    fetchNextPage: vi.fn(),
    hasNextPage: false,
    isFetchingNextPage: false,
  }),
  useCorrectMemory: () => ({ mutate: vi.fn(), isPending: false, isError: false }),
  useLessonsScroll: () => ({
    data: { pages: [{ items: activeLessons, has_more: false, next_cursor: null }] },
    isLoading: false,
    isError: false,
    fetchNextPage: vi.fn(),
    hasNextPage: false,
    isFetchingNextPage: false,
  }),
  useCreateLesson: () => createLessonMock,
  useDeleteLesson: () => deleteLessonMock,
  useKnowledgeScroll: () => ({
    data: { pages: [{ items: activeKnowledge, has_more: false, next_cursor: null }] },
    isLoading: false,
    isError: false,
    fetchNextPage: vi.fn(),
    hasNextPage: false,
    isFetchingNextPage: false,
  }),
  useCreateKnowledge: () => ({ mutate: vi.fn(), isPending: false, isError: false }),
  useUpdateKnowledge: () => ({ mutate: vi.fn(), isPending: false, isError: false }),
  useDeleteKnowledge: () => deleteKnowledgeMock,
}));

vi.mock('../notebook/NotebookPanel', () => ({ default: () => <div>NotebookPanel</div> }));
vi.mock('./ExtractWizard', () => ({ default: () => <div>ExtractWizard</div> }));

function LocationProbe() {
  const loc = useLocation();
  return <div data-testid="route-probe">{loc.pathname}{loc.search}</div>;
}

function createQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function renderMemoryRoute(initialRoute: string) {
  const qc = createQueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <Routes>
          <Route path="/memory" element={<><MemoryPage /><LocationProbe /></>} />
          <Route path="/cortex" element={<LocationProbe />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function parseHref(el: HTMLElement) {
  const href = el.getAttribute('href');
  expect(href).toBeTruthy();
  return new URL(href!, 'http://localhost');
}

describe('MemoryPage Navigation Bridge & Card Deep-Links (T-14a / T-14b / T-14c)', () => {
  beforeEach(() => {
    localStorage.clear();
    activeMemories = mockMemories;
    activeLessons = mockLessons;
    activeKnowledge = mockKnowledge;
    Object.assign(createLessonMock, { isPending: false, isError: false });
    Object.assign(deleteLessonMock, { isPending: false, isError: false });
    Object.assign(deleteKnowledgeMock, { isPending: false, isError: false });
  });

  afterEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
  });

  describe('T-14a: Graph tab & legacy ?tab=graph redirect to /cortex?view=nebulae', () => {
    it('navigates to /cortex?view=nebulae when clicking the Graph tab', async () => {
      renderMemoryRoute('/memory');

      fireEvent.click(screen.getByRole('button', { name: /Graph/i }));

      await waitFor(() =>
        expect(screen.getByTestId('route-probe').textContent).toBe('/cortex?view=nebulae'),
      );
    });

    it('redirects /memory?tab=graph directly to /cortex?view=nebulae', async () => {
      renderMemoryRoute('/memory?tab=graph');

      await waitFor(() =>
        expect(screen.getByTestId('route-probe').textContent).toBe('/cortex?view=nebulae'),
      );
    });
  });

  describe('T-14b: ?tab= URL sync', () => {
    it('activates Lessons tab directly on /memory?tab=lessons', () => {
      renderMemoryRoute('/memory?tab=lessons');
      expect(screen.getByText(/Lessons Learned/)).toBeInTheDocument();
    });

    it('activates Reference Facts tab directly on /memory?tab=facts', () => {
      renderMemoryRoute('/memory?tab=facts');
      expect(screen.getByText(/Reference Facts/)).toBeInTheDocument();
    });

    it('falls back to Memories tab on an invalid ?tab= value and marks aria-selected', () => {
      renderMemoryRoute('/memory?tab=invalid-tab');
      expect(screen.getByText(/Event Memories/)).toBeInTheDocument();
      const memoriesTab = screen.getByRole('tab', { name: /^Memories$/i });
      expect(memoriesTab.getAttribute('type')).toBe('button');
      expect(memoriesTab.getAttribute('aria-selected')).toBe('true');
      expect(screen.getByRole('tab', { name: /^Lessons$/i }).getAttribute('aria-selected')).toBe('false');
    });

    it('syncs ?tab= query parameter and aria-selected when switching tabs', async () => {
      renderMemoryRoute('/memory');

      fireEvent.click(screen.getByRole('tab', { name: /^Lessons$/i }));
      await waitFor(() =>
        expect(screen.getByTestId('route-probe').textContent).toBe('/memory?tab=lessons'),
      );
      expect(screen.getByRole('tab', { name: /^Lessons$/i }).getAttribute('aria-selected')).toBe('true');
      expect(screen.getByText(/Lessons Learned/)).toBeInTheDocument();

      fireEvent.click(screen.getByRole('tab', { name: /^Facts$/i }));
      await waitFor(() =>
        expect(screen.getByTestId('route-probe').textContent).toBe('/memory?tab=facts'),
      );
      expect(screen.getByRole('tab', { name: /^Facts$/i }).getAttribute('aria-selected')).toBe('true');
      expect(screen.getByText(/Reference Facts/)).toBeInTheDocument();
    });
  });

  describe('T-14c: View in Cortex card deep-links', () => {
    it('MemoriesView: expanding rows reveals View in Cortex links for event:{event_id} and fallback memory:{id}', () => {
      const qc = createQueryClient();
      render(
        <QueryClientProvider client={qc}>
          <MemoryRouter>
            <MemoriesView />
          </MemoryRouter>
        </QueryClientProvider>,
      );

      // Expand row with event_id -> event:evt-123
      fireEvent.click(screen.getByText('Stage promotion stuck'));
      const eventLink = screen.getByRole('link', { name: /View in Cortex/i });
      const eventUrl = parseHref(eventLink);
      expect(eventUrl.pathname).toBe('/cortex');
      expect(eventUrl.searchParams.get('view')).toBe('nebulae');
      expect(eventUrl.searchParams.get('focus')).toBe('event:evt-123');

      // Expand row without event_id -> memory:mem-uuid-2
      fireEvent.click(screen.getByText('Legacy unlinked memory'));
      const memLink = screen.getByRole('link', { name: /View in Cortex/i });
      const memUrl = parseHref(memLink);
      expect(memUrl.pathname).toBe('/cortex');
      expect(memUrl.searchParams.get('view')).toBe('nebulae');
      expect(memUrl.searchParams.get('focus')).toBe('memory:mem-uuid-2');
    });

    it('LessonsView: renders View in Cortex link for lesson:{id} with stopPropagation (does not toggle card expansion)', () => {
      const qc = createQueryClient();
      render(
        <QueryClientProvider client={qc}>
          <MemoryRouter>
            <LessonsView />
          </MemoryRouter>
        </QueryClientProvider>,
      );

      const link = screen.getByRole('link', { name: /View in Cortex/i });
      const url = parseHref(link);
      expect(url.pathname).toBe('/cortex');
      expect(url.searchParams.get('view')).toBe('nebulae');
      expect(url.searchParams.get('focus')).toBe('lesson:les-uuid-99');

      // Clicking the link must NOT bubble up and expand the card
      expect(screen.queryByText(/Anti-pattern:/i)).toBeNull();
      fireEvent.click(link);
      expect(screen.queryByText(/Anti-pattern:/i)).toBeNull();
    });

    it('KnowledgeView: renders View in Cortex link for knowledge:{point.id} with stopPropagation (does not toggle card expansion)', () => {
      const qc = createQueryClient();
      render(
        <QueryClientProvider client={qc}>
          <MemoryRouter>
            <KnowledgeView />
          </MemoryRouter>
        </QueryClientProvider>,
      );

      const link = screen.getByRole('link', { name: /View in Cortex/i });
      const url = parseHref(link);
      expect(url.pathname).toBe('/cortex');
      expect(url.searchParams.get('view')).toBe('nebulae');
      expect(url.searchParams.get('focus')).toBe('knowledge:fact-uuid-77');

      // Clicking the link must NOT bubble up and expand the card
      expect(screen.queryByText(/Full fact:/i)).toBeNull();
      fireEvent.click(link);
      expect(screen.queryByText(/Full fact:/i)).toBeNull();
    });

    it('encodes special characters (#, &, ?, /) safely in View in Cortex deep-link focus params', () => {
      const specialEventId = 'evt#1&a=b?c/d';
      const specialLessonId = 'les#2&x=y?z/w';
      const specialFactId = 'fact#3&p=q?r/s';

      activeMemories = [
        {
          id: 'mem-special',
          payload: {
            ...mockMemories[0].payload,
            event_id: specialEventId,
            symptom: 'Special char memory',
          },
        },
      ];
      activeLessons = [
        {
          id: specialLessonId,
          payload: { ...mockLessons[0].payload, lesson_id: specialLessonId },
        },
      ];
      activeKnowledge = [
        {
          id: specialFactId,
          payload: { ...mockKnowledge[0].payload, knowledge_id: specialFactId },
        },
      ];

      const qc = createQueryClient();
      const { unmount } = render(
        <QueryClientProvider client={qc}>
          <MemoryRouter>
            <MemoriesView />
          </MemoryRouter>
        </QueryClientProvider>,
      );
      fireEvent.click(screen.getByText('Special char memory'));
      const memUrl = parseHref(screen.getByRole('link', { name: /View in Cortex/i }));
      expect(memUrl.hash).toBe('');
      expect(memUrl.searchParams.get('view')).toBe('nebulae');
      expect(memUrl.searchParams.get('focus')).toBe(`event:${specialEventId}`);
      unmount();

      const { unmount: unmountLessons } = render(
        <QueryClientProvider client={qc}>
          <MemoryRouter>
            <LessonsView />
          </MemoryRouter>
        </QueryClientProvider>,
      );
      const lessonUrl = parseHref(screen.getByRole('link', { name: /View in Cortex/i }));
      expect(lessonUrl.hash).toBe('');
      expect(lessonUrl.searchParams.get('view')).toBe('nebulae');
      expect(lessonUrl.searchParams.get('focus')).toBe(`lesson:${specialLessonId}`);
      unmountLessons();

      render(
        <QueryClientProvider client={qc}>
          <MemoryRouter>
            <KnowledgeView />
          </MemoryRouter>
        </QueryClientProvider>,
      );
      const factUrl = parseHref(screen.getByRole('link', { name: /View in Cortex/i }));
      expect(factUrl.hash).toBe('');
      expect(factUrl.searchParams.get('view')).toBe('nebulae');
      expect(factUrl.searchParams.get('focus')).toBe(`knowledge:${specialFactId}`);
    });
  });

  describe('Delete dialogs & create error reset guards', () => {
    it('LessonsView: Cancel resets failed delete error, busy Cancel is ignored, create Cancel calls reset', () => {
      const qc = createQueryClient();
      createLessonMock.isError = true;
      const { rerender } = render(
        <QueryClientProvider client={qc}><MemoryRouter><LessonsView /></MemoryRouter></QueryClientProvider>,
      );

      fireEvent.click(screen.getByRole('button', { name: /New Lesson/i }));
      expect(screen.getByRole('alert').textContent).toMatch(/Failed to store lesson/i);
      fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
      expect(createLessonMock.reset).toHaveBeenCalledTimes(1);

      fireEvent.click(screen.getByRole('button', { name: /Delete lesson/i }));
      deleteLessonMock.reset.mockClear();
      deleteLessonMock.isError = true;
      rerender(<QueryClientProvider client={qc}><MemoryRouter><LessonsView /></MemoryRouter></QueryClientProvider>);
      expect(screen.getByRole('alert').textContent).toMatch(/Failed to delete lesson/i);
      fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
      expect(deleteLessonMock.reset).toHaveBeenCalledTimes(1);
      expect(screen.queryByRole('dialog')).toBeNull();

      deleteLessonMock.isError = false;
      deleteLessonMock.isPending = true;
      rerender(<QueryClientProvider client={qc}><MemoryRouter><LessonsView /></MemoryRouter></QueryClientProvider>);
      fireEvent.click(screen.getByRole('button', { name: /Delete lesson/i }));
      fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
      expect(screen.getByRole('dialog')).toBeTruthy();
    });

    it('LessonsView & KnowledgeView: confirm guards double-click and clears only on matching onSuccess', () => {
      const qc = createQueryClient();
      activeLessons = [
        mockLessons[0],
        {
          id: 'les-uuid-100',
          payload: { ...mockLessons[0].payload, lesson_id: 'les-uuid-100', title: 'Second lesson item' },
        },
      ];
      const { unmount } = render(
        <QueryClientProvider client={qc}><MemoryRouter><LessonsView /></MemoryRouter></QueryClientProvider>,
      );
      fireEvent.click(screen.getByRole('button', { name: /Delete lesson Check cluster DNS/i }));
      const lConfirm = screen.getByRole('button', { name: 'Delete' });
      fireEvent.click(lConfirm);
      fireEvent.click(lConfirm);
      expect(deleteLessonMock.mutate).toHaveBeenCalledTimes(1);
      const firstLessonOpts = deleteLessonMock.mutate.mock.calls[0][1] as { onSuccess: () => void; onSettled: () => void };
      act(() => {
        firstLessonOpts.onSuccess();
        firstLessonOpts.onSettled();
      });
      expect(screen.queryByRole('dialog')).toBeNull();

      fireEvent.click(screen.getByRole('button', { name: /Delete lesson Second lesson item/i }));
      expect(screen.getByRole('dialog')).toBeTruthy();
      act(() => { firstLessonOpts.onSuccess(); });
      expect(screen.getByRole('dialog')).toBeTruthy();
      unmount();

      render(<QueryClientProvider client={qc}><MemoryRouter><KnowledgeView /></MemoryRouter></QueryClientProvider>);
      fireEvent.click(screen.getByRole('button', { name: /Delete fact/i }));
      const kConfirm = screen.getByRole('button', { name: 'Delete' });
      fireEvent.click(kConfirm);
      fireEvent.click(kConfirm);
      expect(deleteKnowledgeMock.mutate).toHaveBeenCalledTimes(1);
      const factOpts = deleteKnowledgeMock.mutate.mock.calls[0][1] as { onSuccess: () => void; onSettled: () => void };
      act(() => {
        factOpts.onSuccess();
        factOpts.onSettled();
      });
      expect(screen.queryByRole('dialog')).toBeNull();
    });
  });
});
