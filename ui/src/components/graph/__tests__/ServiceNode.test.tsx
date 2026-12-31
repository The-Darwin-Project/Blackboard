// BlackBoard/ui/src/components/graph/__tests__/ServiceNode.test.tsx
// @ai-rules:
// 1. [Constraint]: Verifies ServiceNode blocks unsafe URL schemes and keeps rel="noopener noreferrer" on https links.
import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import ServiceNode from '../ServiceNode';

vi.mock('@xyflow/react', () => ({
  Handle: () => null,
  Position: { Top: 'top', Bottom: 'bottom' },
}));

function renderNode(sourceRepoUrl: string) {
  return render(
    <ServiceNode
      {...({
        id: 'svc-1',
        type: 'service',
        selected: false,
        zIndex: 1,
        isConnectable: false,
        xPos: 0,
        yPos: 0,
        dragging: false,
        data: {
          label: 'api',
          type: 'service',
          health: 'healthy',
          version: '1.0.0',
          source_repo_url: sourceRepoUrl,
        },
      } as never)}
    />,
  );
}

describe('ServiceNode source URL sanitization', () => {
  it.each(['javascript:alert(1)', 'data:text/html,xss', '//evil.example/repo'])(
    'omits Source link for unsafe URL %s',
    (url) => {
      renderNode(url);
      expect(screen.queryByText(/Source/)).toBeNull();
    },
  );

  it('renders https Source link with rel="noopener noreferrer"', () => {
    renderNode('https://github.com/org/repo');
    const link = screen.getByText(/Source/).closest('a');
    expect(link?.getAttribute('href')).toBe('https://github.com/org/repo');
    expect(link?.getAttribute('rel')).toBe('noopener noreferrer');
  });
});
