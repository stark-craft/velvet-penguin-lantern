import React, { useEffect, useMemo, useState } from 'react';
import Icon from '../news-scrapper/components/Icon.jsx';
import useModalFocus from '../news-scrapper/components/modals/useModalFocus.js';
import { completeViewerPreferences } from '../news-scrapper/api.js';

export default function SamparkPreferencesModal({ open, onClose, taxonomy, initial, onSaved }) {
  const dialogRef = useModalFocus(open, onClose);
  const [step, setStep] = useState(0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [value, setValue] = useState(() => ({
    topics: initial?.topics || [],
    outcomes: initial?.outcomes || [],
    source_families: initial?.source_families || [],
    regions: initial?.regions || ['balanced'],
    surprise_me: initial?.surprise_me !== false,
    show_research_artifacts: initial?.show_research_artifacts === true,
  }));

  const pages = useMemo(() => [
    { key: 'topics', eyebrow: '01 — Intelligence beats', title: 'What deserves your attention?', note: 'Pick 3 to 5 beats. You can tune this anytime.' },
    { key: 'outcomes', eyebrow: '02 — Work outcomes', title: 'What makes a signal useful?', note: 'Choose the developments that influence your work.' },
    { key: 'source_families', eyebrow: '03 — Evidence mix', title: 'Where should your signal come from?', note: 'This changes order — not facts, access, or the shared Briefing.' },
  ], []);

  useEffect(() => {
    if (!open) return;
    setStep(0);
    setSaving(false);
    setError('');
    setValue({
      topics: initial?.topics || [],
      outcomes: initial?.outcomes || [],
      source_families: initial?.source_families || [],
      regions: initial?.regions || ['balanced'],
      surprise_me: initial?.surprise_me !== false,
      show_research_artifacts: initial?.show_research_artifacts === true,
    });
  }, [open, initial]);

  const page = pages[step];
  const selectedCount = value[page.key].length;
  const minimum = page.key === 'topics' ? 3 : 1;
  const maximum = page.key === 'topics' ? 5 : Number.POSITIVE_INFINITY;
  const pageIsValid = selectedCount >= minimum && selectedCount <= maximum;
  const options = taxonomy?.[page.key] || [];

  if (!open) return null;

  const toggle = (key, id) => {
    setValue((cur) => ({
      ...cur,
      [key]: cur[key].includes(id) ? cur[key].filter((v) => v !== id) : [...cur[key], id],
    }));
  };

  const complete = async (payload) => {
    if (saving) return;
    setSaving(true);
    setError('');
    try {
      const result = await completeViewerPreferences(payload);
      onSaved(result?.preferences || payload);
      onClose();
    } catch (e) {
      setError(e?.message || 'Your mix could not be saved.');
    } finally {
      setSaving(false);
    }
  };

  // Skip = starter mix behavior: balanced topics/outcomes/source_families,
  // preserving automatic personalization via behavior rather than explicit choices.
  const handleSkip = async () => {
    const taxonomyTopics = (taxonomy?.topics || []).slice(0, 3).map((o) => o.id);
    const taxonomyOutcomes = (taxonomy?.outcomes || []).slice(0, 3).map((o) => o.id);
    const families = (taxonomy?.source_families || []).map((o) => o.id);
    await complete({
      topics: taxonomyTopics.length >= 3 ? taxonomyTopics : ['ai_models', 'devices_displays', 'policy_markets'],
      outcomes: taxonomyOutcomes.length ? taxonomyOutcomes : ['product_launches', 'competitive_moves', 'risks_incidents'],
      source_families: families.length ? families : ['primary', 'research', 'tech_press', 'business_press', 'industry_trade', 'public_sector', 'india_regional'],
      regions: ['balanced'],
      surprise_me: true,
      show_research_artifacts: false,
    });
  };

  const handleSave = () => complete(value);

  return (
    <div className="sampark-modal-overlay" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <section aria-labelledby="sampark-prefs-title" aria-modal="true" className="sampark-prefs-modal sampark-prefs-wizard" ref={dialogRef} role="dialog" tabIndex={-1}>
        <header className="sampark-prefs-header">
          <div>
            <span className="sampark-prefs-eyebrow">{page.eyebrow}</span>
            <h2 id="sampark-prefs-title">{page.title}</h2>
            <p className="sampark-prefs-subtitle">{page.note}</p>
          </div>
          <button aria-label="Close preferences" disabled={saving} onClick={onClose} type="button"><Icon name="x" size={18} /></button>
        </header>

        <div className="sampark-prefs-progress" role="progressbar" aria-valuemin={1} aria-valuemax={pages.length} aria-valuenow={step + 1} aria-label={`Step ${step + 1} of ${pages.length}`}>
          {pages.map((_, i) => <span key={i} className={i === step ? 'is-active' : i < step ? 'is-done' : ''} />)}
        </div>

        <div className="sampark-prefs-body">
          <div className="sampark-prefs-counter" id="sampark-choice-guidance" role="status">
            {page.key === 'topics' ? `${selectedCount} of 3–5 selected` : `${selectedCount} selected · at least ${minimum}`}
          </div>

          {page.key === 'topics' && value.topics.length > 0 && <div className="tax-selected-beats" aria-label="Selected categories"><strong>Your selected categories</strong><div>{value.topics.map(id => <span key={id}><Icon name="check" size={13}/>{options.find(opt => opt.id === id)?.label || String(id).replaceAll('_',' ')}</span>)}</div></div>}
          <div className={`sampark-prefs-grid${page.key === 'topics' ? ' tax-beats-grid' : ''}`}>
            {options.map((opt) => {
              const active = value[page.key].includes(opt.id);
              const disabled = !active && value[page.key].length >= maximum;
              return (
                <button
                  key={opt.id}
                  aria-pressed={active}
                  className={`sampark-prefs-chip${active ? ' is-active' : ''}`}
                  disabled={disabled}
                  onClick={() => toggle(page.key, opt.id)}
                  type="button"
                >
                  <span className="sampark-chip-mark">{active ? '✓' : '+'}</span> {opt.label}
                </button>
              );
            })}
            {!options.length && <span className="sampark-prefs-empty">No options available</span>}
          </div>

          {step === 2 && (
            <div className="sampark-prefs-extras">
              <div className="sampark-prefs-region">
                <strong>Region balance</strong>
                <div className="sampark-region-choices">
                  {(taxonomy?.regions || []).map((r) => (
                    <button key={r.id} className={value.regions.includes(r.id) ? 'is-active' : ''} onClick={() => setValue((c) => ({ ...c, regions: [r.id] }))} type="button">{r.label}</button>
                  ))}
                </div>
              </div>
              <label className="sampark-surprise">
                <input checked={value.show_research_artifacts} onChange={(e) => setValue((c) => ({ ...c, show_research_artifacts: e.target.checked }))} type="checkbox" />
                <span><strong>Research &amp; Developer Intelligence</strong><small>Include research papers, AI model listings, datasets, GitHub repositories and patents in For You. Regular AI news remains available without this option.</small></span>
              </label>
              <label className="sampark-surprise">
                <input checked={value.surprise_me} onChange={(e) => setValue((c) => ({ ...c, surprise_me: e.target.checked }))} type="checkbox" />
                <span><strong>Surprise me</strong><small>Keep a small window open to signals outside your usual lane.</small></span>
              </label>
            </div>
          )}

          {error && <div className="sampark-prefs-error" role="alert">{error}</div>}
        </div>

        <footer className="sampark-prefs-footer">
          <button className="sampark-skip-btn" disabled={saving} onClick={handleSkip} type="button">{saving ? 'Saving…' : 'Skip — use starter mix'}</button>
          <div className="sampark-prefs-actions">
            {step > 0 && <button className="btn-secondary" disabled={saving} onClick={() => setStep((s) => s - 1)} type="button">Back</button>}
            {step < 2 ? (
              <button aria-describedby="sampark-choice-guidance" className="btn-primary" disabled={!pageIsValid || saving} onClick={() => setStep((s) => s + 1)} type="button">Continue <Icon name="chevR" size={14} /></button>
            ) : (
              <button aria-describedby="sampark-choice-guidance" className="btn-primary" disabled={!pageIsValid || saving} onClick={handleSave} type="button">{saving ? 'Saving…' : 'Save my mix'} {!saving && <Icon name="sparkle" size={14} />}</button>
            )}
          </div>
        </footer>
      </section>
    </div>
  );
}
