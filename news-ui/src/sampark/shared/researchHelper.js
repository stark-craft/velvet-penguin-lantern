// Pure helper for Research reload partial failure handling
export function evaluateReloadResult(discStatus, intelStatus, discError, intelError) {
  const hasDiscovery = discStatus === 'fulfilled';
  const hasIntel = intelStatus === 'fulfilled';
  if (hasDiscovery && hasIntel) {
    return { status: 'success', message: 'Research refreshed successfully.' };
  }
  if (!hasDiscovery && !hasIntel) {
    return { status: 'failure', message: discError?.message || intelError?.message || 'Reload failed', preserve: false };
  }
  // Partial: preserve safely received but return failure
  const msg = discError?.message || intelError?.message || 'Partial reload failure';
  return { status: 'failure', message: msg, preserve: true, partial: true };
}

export function shouldShowSuccess(result) {
  return result.status === 'success';
}

// Single-flight guard for Research refresh: ensures exactly one concurrent
// refresh request while one is already running. Used by ResearchOverview
// (via SamparkResearch) to prevent duplicate provider refreshes.
export function createSingleFlight() {
  let running = false;
  return {
    isRunning: () => running,
    tryStart: () => {
      if (running) return false;
      running = true;
      return true;
    },
    finish: () => {
      running = false;
    },
  };
}

// Alias kept for readability at call sites.
export const createRefreshGuard = createSingleFlight;

// Presentation only: shared by Research and For You. Never rewrite IDs or URLs.
export function researchArtifactTitle(artifact) {
  const clean = value => typeof value === 'string' ? value.trim() : '';
  const title = clean(artifact?.title);
  const kind = artifact?.kind || artifact?.content_type;
  if (!['repository', 'model', 'dataset'].includes(kind)) return title;
  const id = clean(artifact?.artifact_id) || clean(artifact?.id) || clean(artifact?.full_name);
  const fullName = clean(artifact?.full_name);
  const name = clean(artifact?.name);
  const qualified = value => /^[^/\s]+\/[^/\s]+$/.test(value);
  const leaf = value => qualified(value) ? value.split('/')[1] : value;
  // A separately supplied human-readable title is authoritative for display.
  // Raw identifiers and repository names get the presentation-only treatment.
  if (title && title !== id && title !== fullName && title !== name &&
      title !== leaf(id) && title !== leaf(fullName) && !(qualified(title) && !qualified(id) && !qualified(fullName))) return title;
  const raw = name && !qualified(name) && !/^Untitled\b/i.test(name)
    ? name : leaf(title || fullName || id);
  const acronyms = new Set(['ai','ml','llm','llms','nlp','api','sdk','gpu','cpu','ocr','rag','rl','ui','ux','ecc','sql','http','https','gguf','gpt','bert','tts','asr','mcp','cuda','onnx','vlm','vlms','vl','fp16','fp32','bf16','int8']);
  return raw.replace(/[-_]+/g, ' ').trim().split(/\s+/).map(word => {
    if (acronyms.has(word.toLowerCase())) return word.toUpperCase();
    // Keep existing brand capitalization, numeric versions and parameter sizes.
    if (/^v\d/i.test(word) || /[A-Z]/.test(word)) return word;
    return word.replace(/^[a-z]/, first => first.toUpperCase());
  }).join(' ');
}
