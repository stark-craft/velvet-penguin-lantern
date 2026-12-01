// Pure helpers for the Scheduler status contract. The backend returns
// is_active/mode/message/last_started_at/last_completed_at/next_run/last_error,
// last_failed_profiles, active_manual_jobs, capacity_remaining, and pipeline —
// never status/last_run. Tested behaviorally; SamparkScheduler renders from these.

export function describeSchedulerStatus(data) {
  const d = data || {};
  const isActive = Boolean(d.is_active);
  const mode = String(d.mode || (isActive ? 'running' : 'idle'));
  return {
    isActive,
    manualActive: Number(d.active_manual_jobs || 0) > 0,
    capacityOut: d.capacity_remaining !== undefined && Number(d.capacity_remaining) <= 0,
    label: isActive ? `Active · ${mode}` : `Idle · ${mode}`,
    lastStarted: d.last_started_at || '',
    lastCompleted: d.last_completed_at || '',
    lastRun: d.last_completed_at || d.last_started_at || '',
    nextRun: d.next_run || '',
    lastError: d.last_error || '',
    failedProfiles: Array.isArray(d.last_failed_profiles) ? d.last_failed_profiles : [],
    pipelineMode: (d.pipeline || {}).mode || '',
    degraded: Boolean(
      ((d.pipeline || {}).web_search_enabled || (d.pipeline || {}).chat_summary_enabled) &&
      (d.pipeline || {}).credentials_ready === false,
    ),
  };
}

export function isRunDisabled(data, localPending = false) {
  if (localPending) return true;
  const s = describeSchedulerStatus(data);
  return s.isActive || s.manualActive || s.capacityOut || Boolean(data?.run_queued) || data?.scheduler_owner === false;
}

export function isConflictStatus(status) {
  return Number(status) === 409;
}

const schedulerTimeFormatter = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata',
  day: '2-digit', month: 'short', year: 'numeric',
  hour: '2-digit', minute: '2-digit', second: '2-digit',
  hour12: true,
});

// Scheduler API timestamps are offset-aware UTC ISO strings. Never rely on
// the browser's own locale or timezone for this India-based workspace.
export function formatSchedulerTime(value) {
  if (!value) return '—';
  if (typeof value !== 'string' || !/(?:Z|[+-]\d{2}:\d{2})$/i.test(value)) return '—';
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return '—';
  const parts = Object.fromEntries(schedulerTimeFormatter.formatToParts(date).map(part => [part.type, part.value]));
  return `${parts.day} ${parts.month} ${parts.year}, ${parts.hour}:${parts.minute}:${parts.second} ${parts.dayPeriod.toUpperCase()} IST`;
}
