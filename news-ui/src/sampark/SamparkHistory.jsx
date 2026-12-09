import React, { useEffect, useRef, useState } from 'react';
import Icon from '../news-scrapper/components/Icon.jsx';
import { getHistoryList, getHistoryFile } from '../news-scrapper/api.js';
import { normalizeList } from '../news-scrapper/utils/normalize.js';
import { articleKey } from '../news-scrapper/utils/intelligence.js';
import SamparkWorkspaceShell from './shared/SamparkWorkspaceShell.jsx';
import { useArticleEngagement } from './shared/useArticleEngagement.js';
import ArticleModal from '../news-scrapper/components/modals/ArticleModal.jsx';
import { archiveRegionLabel, filterArchiveRegion } from './shared/newsMetadata.js';

export default function SamparkHistory() {
  const [runs, setRuns] = useState([]);
  const [state, setState] = useState({ status: 'loading', error: '' });
  const [selected, setSelected] = useState(null);
  const [items, setItems] = useState([]);
  const [loadingItems, setLoadingItems] = useState(false);
  const [regionFilter, setRegionFilter] = useState('all');
  const [visibleCount, setVisibleCount] = useState(30);
  const archiveRequest = useRef(0);

  const load = async () => {
    setState({ status: 'loading', error: '' });
    try {
      const res = await getHistoryList();
      const list = Array.isArray(res?.files) ? res.files : Array.isArray(res) ? res : [];
      setRuns(list.slice(0, 30));
      setState({ status: 'ready', error: '' });
    } catch (e) {
      setState({ status: 'error', error: e?.message || 'Could not load briefing archives.' });
    }
  };

  useEffect(() => { load(); }, []);

  const [detailError, setDetailError] = useState('');
  const [openArticle, setOpenArticle] = useState(null);
  const engagement = useArticleEngagement(openArticle || {}, { surface: 'history_archive' });
  const handleCloseDossier = () => { engagement.onDossierClose(); setOpenArticle(null); };
  const openArticleId = openArticle ? articleKey(openArticle) : '';
  useEffect(()=>{ if(openArticle && openArticleId) engagement.onDossierOpen(openArticle); }, [openArticleId]);
  const openRun = async (run) => {
    const request = ++archiveRequest.current;
    setSelected(run);
    setVisibleCount(30);
    setLoadingItems(true);
    setDetailError('');
    try {
      const data = await getHistoryFile(run.filename || run.name || '');
      if (archiveRequest.current !== request) return;
      // Backend contract: { status: "success", results: [...] } ; keep compat with items/result for legacy
      const raw = data?.results ?? data?.items ?? data?.result ?? (Array.isArray(data) ? data : []);
      if (Array.isArray(data) && data.length === 0 && data?.status === 'success') {
        // empty success
      }
      if (data?.status === 'error' || data?.detail) throw new Error(data?.detail || data?.message || 'Archive could not be loaded');
      const list = normalizeList(Array.isArray(raw) ? raw.filter(Boolean).map(item => ({...item, region: archiveRegionLabel(item)})) : []);
      setItems(list);
      if (!list.length && data?.status === 'success') {
        // genuine empty
        setDetailError('');
      }
    } catch (e) {
      if (archiveRequest.current !== request) return;
      const status = e?.status;
      if (status === 404) setDetailError('Archive not found (404).');
      else if (status === 403) setDetailError('Permission denied.');
      else if (e?.message?.includes('malformed') || e?.message?.includes('JSON')) setDetailError('Malformed archive.');
      else if (e?.message?.includes('Network') || status === 0) setDetailError('Network failure.');
      else setDetailError(e?.message || 'Archive could not be loaded.');
      setItems([]);
    } finally {
      if (archiveRequest.current === request) setLoadingItems(false);
    }
  };
  const regionOptions = [...new Set(['Local', 'Global', ...items.map(archiveRegionLabel), ...(regionFilter === 'all' ? [] : [regionFilter])])];
  const filteredItems = filterArchiveRegion(items, regionFilter);

  if (state.status === 'loading') return <SamparkWorkspaceShell title="Briefing Archives" description="Daily briefing snapshots and approved feeds. Private to your workspace." loading />;
  if (state.status === 'error') return <SamparkWorkspaceShell title="Briefing Archives" description="Daily briefing snapshots and approved feeds." error={state.error} onRetry={load} />;
  if (!runs.length) return <SamparkWorkspaceShell title="Briefing Archives" description="Daily briefing snapshots and approved feeds." empty={{ icon: 'archive', title: 'No archives yet', description: 'Briefing archives appear after the first scheduler run.' }} />;

  return (
    <SamparkWorkspaceShell title="Briefing Archives" description="Daily briefing snapshots and approved feeds. Select a date to view its stories.">
      <div className="sampark-history-layout">
        <div className="sampark-history-list">
          {runs.map((run, idx) => (
            <button key={run.filename || idx} className={`sampark-history-row ${selected?.filename === run.filename ? 'is-active' : ''}`} onClick={() => openRun(run)} type="button">
              <span className="sampark-history-date">{run.display || run.filename || `Archive ${idx + 1}`}</span>
              <small>{run.count ? `${run.count} stories` : ''}</small>
            </button>
          ))}
        </div>
        <div className="sampark-history-detail">
          {selected && <div className="sampark-history-region-filter"><label><span>Region</span><select aria-label="Filter briefing archive by region" value={regionFilter} onChange={event => { setRegionFilter(event.target.value); setVisibleCount(30); }}><option value="all">All regions</option>{regionOptions.map(region => <option key={region} value={region}>{region}</option>)}</select></label>{!loadingItems && !detailError && <small role="status">{filteredItems.length} of {items.length} stories</small>}</div>}
          {!selected ? <p className="sampark-history-hint">Select an archive date to view its briefing.</p> : loadingItems ? <div className="sampark-workspace-loading"><span className="sampark-spinner" /> Loading archive…</div> : detailError ? <div role="alert" className="sampark-workspace-empty is-error"><Icon name="warning" size={20} /><p>{detailError}</p><button className="btn-secondary" onClick={()=> selected && openRun(selected)} type="button">Retry</button></div> : !filteredItems.length ? <p>{items.length ? 'No stories match this region.' : 'No stories'}</p> : (
            <>
            <div className="sampark-history-grid">
              {filteredItems.slice(0, visibleCount).map((item) => (
                <button key={articleKey(item)} className="sampark-history-card" type="button" onClick={()=> setOpenArticle(item)} style={{ textAlign:'left', cursor:'pointer' }}>
                  <small>{item.src || item.source || 'Source'} · {archiveRegionLabel(item)} · {item.date || ''}</small>
                  <strong>{item.title}</strong>
                </button>
              ))}
            </div>
            {filteredItems.length > visibleCount && <button type="button" className="btn-secondary sampark-history-more" onClick={() => setVisibleCount(count => count+30)}>Show more ({filteredItems.length-visibleCount} remaining)</button>}
            </>
          )}
          {openArticle && (
            <ArticleModal
              item={openArticle}
              onClose={handleCloseDossier}
              onSourceOpen={() => engagement.onSourceOpen()}
            />
          )}
        </div>
      </div>
    </SamparkWorkspaceShell>
  );
}
