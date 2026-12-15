// gemini-sidecar/event-transport.js
// @ai-rules:
// 1. [Pattern]: Ensures event document is staged at {workDir}/events/event-{eventId}.md before CLI execution.
// 2. [Pattern]: Multi-stage staging: local workspace copy -> REST fetch from Brain (/events/{id}/document).
// 3. [Constraint]: Idempotent and fail-open with warnings (does not crash task if network down).

const fs = require('fs');
const path = require('path');
const { BRAIN_HTTP_URL, DEFAULT_WORK_DIR } = require('./config');
const state = require('./state');

async function stageEventDocument(eventId, content) {
  if (!eventId || !content) return;
  const defaultDir = process.env.DEFAULT_WORK_DIR || DEFAULT_WORK_DIR;
  const dirs = new Set([
    '/data/workspace/events',
    path.join(defaultDir, 'events'),
  ]);
  for (const dir of dirs) {
    try {
      fs.mkdirSync(dir, { recursive: true });
      fs.writeFileSync(path.join(dir, `event-${eventId}.md`), content);
    } catch {}
  }
}

async function ensureEventDocument(workDir, eventId, taskToken = null, { signal, isAborted } = {}) {
  if (!eventId || eventId === 'unknown' || signal?.aborted || isAborted?.()) return;
  const targetDir = path.join(workDir, 'events');
  const targetPath = path.join(targetDir, `event-${eventId}.md`);

  if (fs.existsSync(targetPath)) return;

  const workspacePath = `/data/workspace/events/event-${eventId}.md`;
  if (fs.existsSync(workspacePath)) {
    try {
      if (signal?.aborted || isAborted?.()) return;
      fs.mkdirSync(targetDir, { recursive: true });
      fs.copyFileSync(workspacePath, targetPath);
      console.log(`[event-transport] Staged event doc from workspace -> ${targetPath}`);
      return;
    } catch (err) {
      console.warn(`[event-transport] Failed to copy from workspace: ${err.message}`);
    }
  }

  const brainUrl = process.env.BRAIN_HTTP_URL || BRAIN_HTTP_URL;
  if (brainUrl) {
    if (signal?.aborted || isAborted?.()) return;
    const url = `${brainUrl}/events/${eventId}/document`;
    try {
      const activeTask = state.getCurrentTask();
      const token = taskToken || (activeTask?.taskId ? state.getTaskToken(activeTask.taskId) : null);
      const fetchOpts = {
        ...(token ? { headers: { 'X-Darwin-Task-Token': token } } : {}),
        ...(signal ? { signal } : {}),
      };
      const res = Object.keys(fetchOpts).length ? await fetch(url, fetchOpts) : await fetch(url);
      if (signal?.aborted || isAborted?.()) return;
      if (res.ok) {
        const content = await res.text();
        if (signal?.aborted || isAborted?.()) return;
        fs.mkdirSync(targetDir, { recursive: true });
        fs.writeFileSync(targetPath, content);
        await stageEventDocument(eventId, content);
        console.log(`[event-transport] Fetched and staged event doc -> ${targetPath} (${content.length} chars)`);
      } else {
        console.warn(`[event-transport] Fetch failed (${res.status}) from ${url}`);
      }
    } catch (err) {
      if (signal?.aborted || isAborted?.()) return;
      console.warn(`[event-transport] Fetch error from ${url}: ${err.message}`);
    }
  }
}

module.exports = { ensureEventDocument, stageEventDocument };
