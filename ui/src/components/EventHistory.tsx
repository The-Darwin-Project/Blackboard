// BlackBoard/ui/src/components/EventHistory.tsx
// @ai-rules:
// 1. [Pattern]: Two-state layout. No selection: full table/grid. Selection: compact card strip + full-width report.
// 2. [Pattern]: Primary /reports and /reports?id=<eventId> view (legacy ReportsPage retired; no /reports/:eventId path param to avoid FastAPI API collision).
// 3. [Pattern]: URL state via useSearchParams for shareable filter & report links.
// 4. [Pattern]: CompactCardStrip auto-scrolls selected card into view. Horizontal scroll for navigation.
import { useState, useMemo, useCallback, useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { getReport } from '../api/client';
import { useReportSearch } from '../hooks/useReportSearch';
import { useDebouncedValue } from '../hooks/useDebouncedValue';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { scopedKey } from '../utils/workspaceScope';
import { DOMAIN_COLORS, SEVERITY_COLORS } from '../constants/colors';
import { resolveDescription } from '../utils/eventFormat';
import EventHistoryToolbar, { timeRangeToEpoch } from './EventHistoryToolbar';
import EventHistoryTable from './EventHistoryTable';
import EventHistoryGrid from './EventHistoryGrid';
import ReportContent from './ReportContent';
import ReportToolbar from './ReportToolbar';
import { EmptyState, ErrorState, LoadingSkeleton } from './ui/EmptyErrorState';

type ViewMode = 'table' | 'grid';
type TimeRange = '1h' | '6h' | '24h' | '7d' | '30d';

export default function EventHistory() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { queryScopeKey } = useWorkspaceScope();

  const [viewMode, setViewMode] = useState<ViewMode>(() => {
    try {
      return localStorage.getItem('darwin:eventHistoryView') === 'grid' ? 'grid' : 'table';
    } catch {
      return 'table';
    }
  });
  const [timeRange, setTimeRange] = useState<TimeRange>(
    () => (searchParams.get('range') as TimeRange) || '24h',
  );
  const [service, setService] = useState(() => searchParams.get('service') || '');
  const [source, setSource] = useState(() => searchParams.get('source') || '');
  const [searchQuery, setSearchQuery] = useState(() => searchParams.get('q') || '');
  const debouncedQuery = useDebouncedValue(searchQuery, 300);
  const selectedId = searchParams.get('id');

  useEffect(() => {
    try {
      localStorage.setItem('darwin:eventHistoryView', viewMode);
    } catch {
      // Ignore storage quota / privacy mode errors
    }
  }, [viewMode]);

  const filters = useMemo(() => {
    const { startTime, endTime } = timeRangeToEpoch(timeRange);
    return {
      startTime,
      endTime,
      service: service || undefined,
      source: source || undefined,
      q: debouncedQuery || undefined,
    };
  }, [timeRange, service, source, debouncedQuery]);

  const {
    data,
    isLoading,
    isError,
    refetch,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useReportSearch(filters);

  const allReports = useMemo(
    () => data?.pages.flatMap((p) => p.items) ?? [],
    [data],
  );

  const serviceOptions = useMemo(() => {
    const set = new Set(allReports.map((r) => r.service));
    return [...set].sort();
  }, [allReports]);

  const sourceOptions = useMemo(() => {
    const set = new Set(allReports.map((r) => r.source));
    for (const s of ['aligner', 'chat', 'headhunter', 'jarvis', 'slack', 'timekeeper']) set.add(s);
    return [...set].sort();
  }, [allReports]);

  const buildFilterParams = useCallback((): Record<string, string> => {
    const p: Record<string, string> = {};
    if (timeRange !== '24h') p.range = timeRange;
    if (service) p.service = service;
    if (source) p.source = source;
    if (searchQuery) p.q = searchQuery;
    return p;
  }, [timeRange, service, source, searchQuery]);

  const syncParams = useCallback(() => {
    const p = buildFilterParams();
    if (selectedId) p.id = selectedId;
    const nextSearch = new URLSearchParams(p).toString();
    if (nextSearch !== searchParams.toString()) {
      setSearchParams(p, { replace: true });
    }
  }, [buildFilterParams, selectedId, searchParams, setSearchParams]);

  useEffect(syncParams, [syncParams]);

  const onSelect = useCallback((id: string) => {
    if (!selectedId) {
      window.dispatchEvent(new CustomEvent('darwin:collapseSidebar'));
    }
    const p = buildFilterParams();
    p.id = id;
    setSearchParams(p, { replace: true });
  }, [selectedId, buildFilterParams, setSearchParams]);

  const onClose = useCallback(() => {
    window.dispatchEvent(new CustomEvent('darwin:expandSidebar'));
    setSearchParams(buildFilterParams(), { replace: true });
  }, [buildFilterParams, setSearchParams]);

  const {
    data: selectedReport,
    isLoading: reportLoading,
    isError: reportError,
    refetch: refetchReport,
  } = useQuery({
    queryKey: scopedKey(['report', selectedId], queryScopeKey),
    queryFn: () => getReport(selectedId!),
    enabled: !!selectedId,
  });

  const hasActiveFilters = Boolean(service || source || searchQuery || timeRange !== '24h');
  const clearFilters = useCallback(() => {
    setService('');
    setSource('');
    setSearchQuery('');
    setTimeRange('24h');
  }, []);

  return (
    <div className="h-full flex flex-col">
      <div data-no-print>
        <EventHistoryToolbar
          viewMode={viewMode}
          onViewModeChange={setViewMode}
          timeRange={timeRange}
          onTimeRangeChange={setTimeRange}
          service={service}
          onServiceChange={setService}
          source={source}
          onSourceChange={setSource}
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          serviceOptions={serviceOptions}
          sourceOptions={sourceOptions}
        />
      </div>

      <div className="flex-1 flex flex-col overflow-hidden">
        {selectedId ? (
          <>
            {/* Collapsed: horizontal card strip */}
            <CompactCardStrip
              reports={allReports}
              selectedId={selectedId}
              onSelect={onSelect}
              onClose={onClose}
            />

            {/* Report detail -- full width, full remaining height */}
            <div className="flex-1 flex flex-col overflow-hidden">
              {reportError && !selectedReport ? (
                <div className="p-6">
                  <ErrorState
                    message="Failed to load report."
                    onRetry={() => void refetchReport()}
                  />
                </div>
              ) : reportLoading || !selectedReport ? (
                <div className="p-6">
                  <LoadingSkeleton rows={4} heightClass="h-20" label="Loading report…" />
                </div>
              ) : (
                <>
                  {reportError && (
                    <div role="alert" className="mx-6 mt-4 flex items-center justify-between gap-2 rounded-lg border border-red-500/40 bg-red-950/30 px-3 py-2 text-xs text-red-200">
                      <span>Failed to refresh report. Showing last loaded report.</span>
                      <button
                        type="button"
                        onClick={() => void refetchReport()}
                        className="text-red-100 underline hover:text-white cursor-pointer"
                      >
                        Retry
                      </button>
                    </div>
                  )}
                  <ReportContent report={selectedReport} />
                  <ReportToolbar markdown={selectedReport.markdown} eventId={selectedReport.event_id} />
                </>
              )}
            </div>
          </>
        ) : (
          <>
            {/* Expanded: full table or grid */}
            <div className="flex-1 flex flex-col overflow-hidden">
              {isError && data && (
                <div role="alert" className="mx-4 mt-4 flex items-center justify-between gap-2 rounded-lg border border-red-500/40 bg-red-950/30 px-3 py-2 text-xs text-red-200">
                  <span>Failed to refresh events. Showing last loaded results.</span>
                  <button
                    type="button"
                    onClick={() => void refetch()}
                    className="text-red-100 underline hover:text-white cursor-pointer"
                  >
                    Retry
                  </button>
                </div>
              )}
              {isLoading ? (
                <div className="p-4">
                  <LoadingSkeleton rows={6} heightClass="h-12" label="Loading events…" />
                </div>
              ) : isError && !data ? (
                <div className="p-4">
                  <ErrorState
                    message="Failed to load events."
                    onRetry={() => void refetch()}
                  />
                </div>
              ) : allReports.length === 0 ? (
                <div className="p-6">
                  <EmptyState
                    message="No closed event reports yet."
                    isFiltered={hasActiveFilters}
                    filterHint="No events match your active filters."
                    onClearFilter={clearFilters}
                  />
                </div>
              ) : viewMode === 'table' ? (
                <EventHistoryTable reports={allReports} selectedId={selectedId} onSelect={onSelect} />
              ) : (
                <EventHistoryGrid reports={allReports} selectedId={selectedId} onSelect={onSelect} />
              )}
            </div>

            {/* Load more */}
            {hasNextPage && (
              <div className="p-3 border-t border-border text-center">
                <button
                  onClick={() => fetchNextPage()}
                  disabled={isFetchingNextPage}
                  className="text-xs text-accent hover:underline disabled:opacity-50"
                >
                  {isFetchingNextPage ? 'Loading...' : `Load more (showing ${allReports.length} results)`}
                </button>
              </div>
            )}
            {!hasNextPage && allReports.length > 0 && (
              <div className="p-2 text-center text-xs text-text-muted">
                All {allReports.length} results
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}

function CompactCardStrip({ reports, selectedId, onSelect, onClose }: {
  reports: import('../api/types').ReportMeta[];
  selectedId: string;
  onSelect: (id: string) => void;
  onClose: () => void;
}) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const selectedRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    selectedRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
  }, [selectedId]);

  return (
    <div data-no-print className="flex-shrink-0 border-b border-border bg-bg-secondary">
      <div className="flex items-center gap-2 px-2 py-1.5">
        <button
          type="button"
          onClick={onClose}
          className="flex-shrink-0 text-xs bg-accent text-white rounded-md px-2.5 py-1 font-medium hover:bg-accent/80"
          title="Back to full list"
          aria-label="Back to full list"
        >
          &#x2190;
        </button>
        <div ref={scrollRef} className="flex-1 flex gap-1.5 overflow-x-auto scrollbar-thin py-0.5">
          {reports.map((r) => {
            const isSelected = r.event_id === selectedId;
            const rawDomain = r.domain || 'complicated';
            const dc = Object.hasOwn(DOMAIN_COLORS, rawDomain)
              ? DOMAIN_COLORS[rawDomain as keyof typeof DOMAIN_COLORS]
              : DOMAIN_COLORS.complicated;
            const sc = Object.hasOwn(SEVERITY_COLORS, r.severity)
              ? SEVERITY_COLORS[r.severity]
              : SEVERITY_COLORS.info;
            return (
              <button
                key={r.event_id}
                ref={isSelected ? selectedRef : undefined}
                onClick={() => onSelect(r.event_id)}
                className={`flex-shrink-0 rounded-lg px-3 py-1.5 text-left transition-all outline-none ${
                  isSelected ? 'ring-2 ring-accent bg-bg-tertiary' : 'bg-bg-primary hover:bg-bg-tertiary'
                }`}
                style={{ borderLeft: `3px solid ${dc.border}`, minWidth: 180, maxWidth: 240 }}
              >
                <div className="flex items-center gap-1.5 mb-0.5">
                  <span className="text-xs font-medium text-text-primary truncate">{r.service}</span>
                  <span style={{ background: sc.bg, color: sc.text, padding: '1px 6px', borderRadius: 8, fontSize: 10, fontWeight: 600 }}>
                    {sc.label}
                  </span>
                </div>
                <div className="text-[11px] text-text-muted truncate">
                  {resolveDescription(r.display_text, r.reason)}
                </div>
                <div className="text-[10px] text-text-muted mt-0.5">
                  {new Date(r.closed_at).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' })} · {r.turns}t
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
