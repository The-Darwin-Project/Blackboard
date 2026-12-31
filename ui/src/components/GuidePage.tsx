// BlackBoard/ui/src/components/GuidePage.tsx
// @ai-rules:
// 1. [Pattern]: Static content page consuming useConfig hook for contactEmail + feedbackFormUrl.
// 2. [Constraint]: No PII collection. Content is purely informational -- AI transparency compliance.
// 3. [Pattern]: 9 sections matching the AI Transparency & Compliance plan; uses @theme tokens and max-w-3xl measure.
import type { ReactNode } from 'react';
import { useConfig } from '../hooks/useConfig';
import { parseHttpUrl } from '../utils/safeOpen';

const EMAIL_RE = /^[^\s@?&#]+@[^\s@?&#]+\.[^\s@?&#]+$/;

const EXAMPLE_PROMPTS = [
  { prompt: '"Check MR !297 status"', behavior: 'Developer investigates, reports state' },
  { prompt: '"Retest and merge if passes"', behavior: 'Developer retests, Brain monitors, auto-merges' },
  { prompt: '"Scale down get-builds to 1 replica"', behavior: 'SysAdmin modifies Helm values via GitOps' },
];

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mb-6">
      <h2 className="text-base font-semibold text-text-primary mb-2 border-b border-border pb-1.5">
        {title}
      </h2>
      <div className="text-sm text-text-secondary leading-relaxed">{children}</div>
    </section>
  );
}

export default function GuidePage() {
  const { data: config, isLoading } = useConfig();
  const safeFeedbackUrl = parseHttpUrl(config?.feedbackFormUrl)?.href;
  const rawEmail = typeof config?.contactEmail === 'string' ? config.contactEmail.trim() : '';
  const validContactEmail = EMAIL_RE.test(rawEmail) ? rawEmail : null;

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="max-w-3xl mx-auto">
        <h1 className="text-xl font-bold text-text-primary mb-6">Darwin Brain User Guide</h1>

        <Section title="1. Overview">
          <p>Darwin Brain is an autonomous cloud operations system that coordinates AI agents to investigate, plan, and execute infrastructure and code changes. It reduces operational toil, accelerates incident response, and automates merge request lifecycle management.</p>
        </Section>

        <Section title="2. Features">
          <ul className="list-disc pl-5 space-y-1">
            <li><strong className="text-text-primary">Agent Roster:</strong> Architect (strategy), SysAdmin (execution), Developer (code), QE (verification), Aligner (observation)</li>
            <li><strong className="text-text-primary">Slack Integration:</strong> Bidirectional event mirroring with approval buttons</li>
            <li><strong className="text-text-primary">Deep Memory:</strong> Closed events are archived to vector storage for pattern recognition</li>
            <li><strong className="text-text-primary">Progressive Skills:</strong> Agents load phase-specific capabilities as conversations evolve</li>
          </ul>
        </Section>

        <Section title="3. Limitations">
          <ul className="list-disc pl-5 space-y-1">
            <li>AI responses may contain inaccuracies. The Brain relies on LLM reasoning which can misclassify events, miss context, or produce incorrect recommendations.</li>
            <li>Pipeline and MR status checks depend on API access and may lag real-time state.</li>
            <li>The system cannot perform actions outside its declared tools -- no direct cluster mutations, no arbitrary code execution.</li>
          </ul>
        </Section>

        <Section title="4. Example Prompts">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-xs">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left py-1.5 px-2 text-text-muted font-medium">Prompt</th>
                  <th className="text-left py-1.5 px-2 text-text-muted font-medium">Expected Behavior</th>
                </tr>
              </thead>
              <tbody>
                {EXAMPLE_PROMPTS.map((ex) => (
                  <tr key={ex.prompt} className="border-b border-border/50 last:border-b-0">
                    <td className="py-1.5 px-2 font-mono text-accent">{ex.prompt}</td>
                    <td className="py-1.5 px-2 text-text-secondary">{ex.behavior}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>

        <Section title="5. Personal Information Notice">
          <p className="rounded-lg border border-red-500/40 bg-red-950/30 p-3 text-red-100">
            <strong>Do not enter personal information</strong> (passwords, tokens, PII) into the chat interface. Event conversations are stored in Redis and may be archived to vector storage for operational learning.
          </p>
        </Section>

        <Section title="6. Session Retention">
          <p>Conversation history is retained per event in Redis. Each event has its own conversation. Closed events are archived to deep memory (vector database) for pattern recognition. There is no per-user session -- all interactions are event-scoped.</p>
        </Section>

        <Section title="7. Accuracy Disclaimer">
          <p className="rounded-lg border border-amber-500/40 bg-amber-950/30 p-3 text-amber-100">
            All AI-generated responses should be reviewed for accuracy and relevance before acting on them. Darwin Brain assists with operational tasks but <strong>does not replace human judgment</strong> for critical decisions.
          </p>
        </Section>

        <Section title="8. Feedback">
          <p>Submit feedback on AI response quality using the <strong className="text-text-primary">thumbs up/down buttons</strong> on each response in the conversation view.</p>
          {isLoading ? (
            <span className="text-text-muted">Loading...</span>
          ) : safeFeedbackUrl ? (
            <p className="mt-1">For detailed feedback or issues, use the <a href={safeFeedbackUrl} target="_blank" rel="noopener noreferrer" className="text-accent underline hover:text-accent-hover">feedback form</a>.</p>
          ) : null}
        </Section>

        <Section title="9. Contact">
          {isLoading ? (
            <span className="text-text-muted">Loading...</span>
          ) : validContactEmail ? (
            <p>Questions? Contact <a href={`mailto:${validContactEmail}`} className="text-accent underline hover:text-accent-hover">{validContactEmail}</a>.</p>
          ) : (
            <p>Questions? Contact the Darwin team.</p>
          )}
        </Section>
      </div>
    </div>
  );
}
