import { useEffect, useRef, useState } from 'react';
import { getViewerReactions, setViewerReaction } from '../../news-scrapper/api.js';
import { reactionIdentity } from '../../news-scrapper/utils/intelligence.js';
import { REACTION_UPDATED, matchesReactionUpdate, reactionReadTicket, reactionReadIsCurrent, reactionSnapshot } from '../../news-scrapper/utils/reactionSync.js';
import { computeOptimisticVote } from './reactionHelper.js';

// Each opened Samsung reader resolves the authoritative snapshot. Nothing is
// written until a user explicitly chooses a reaction.
export default function useDossierReactions(item) {
  const identity = reactionIdentity(item);
  const [state, setState] = useState(null);
  const [busyId, setBusyId] = useState('');
  const [errorState, setErrorState] = useState(null);
  const [retry, setRetry] = useState(0);
  const lock = useRef('');
  const generation = useRef(0);
  const snapshot = state?.identity === identity ? state.snapshot : null;
  const error = errorState?.identity === identity ? errorState.message : '';

  useEffect(() => {
    const token = ++generation.current;
    if (!identity) return undefined;
    let disposed = false;
    let running = false;
    const load = async () => {
      const ticket = reactionReadTicket();
      if (running || ticket === null || lock.current === identity) return;
      running = true;
      try {
        const response = await getViewerReactions([identity]);
        if (disposed || token !== generation.current || !reactionReadIsCurrent(ticket)) return;
        const next = reactionSnapshot(response?.reactions?.[identity]);
        setState({ identity, snapshot: next });
        setErrorState(null);
      } catch (e) {
        if (!disposed && token === generation.current) {
          setErrorState({ identity, message: e?.message || 'Reactions unavailable.' });
        }
      } finally { running = false; }
    };
    const onUpdate = event => {
      if (matchesReactionUpdate(item, event.detail)) {
        setState({ identity, snapshot: event.detail.snapshot });
        setErrorState(null);
      }
    };
    load();
    const timer = window.setInterval(load, 12_000);
    window.addEventListener(REACTION_UPDATED, onUpdate);
    window.addEventListener('focus', load);
    return () => {
      disposed = true;
      window.clearInterval(timer);
      window.removeEventListener(REACTION_UPDATED, onUpdate);
      window.removeEventListener('focus', load);
    };
    // item content is stable for this identity.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [identity, retry]);

  async function vote(_item, next) {
    if (!identity || !snapshot || lock.current || !['like', 'dislike', 'neutral'].includes(next)) return;
    const token = generation.current;
    lock.current = identity;
    setBusyId(identity);
    setErrorState(null);
    const previous = snapshot;
    setState({ identity, snapshot: computeOptimisticVote(previous, previous.viewer_reaction, next) });
    try {
      const response = await setViewerReaction(item, next);
      if (token === generation.current) setState({ identity, snapshot: reactionSnapshot(response) });
    } catch (e) {
      if (token === generation.current) {
        setState({ identity, snapshot: previous });
        setErrorState({ identity, message: e?.message || 'Your reaction could not be saved.' });
      }
    } finally {
      lock.current = '';
      setBusyId('');
    }
  }

  return { snapshot, error, ready: Boolean(snapshot), busy: busyId === identity,
    onVote: snapshot && !busyId ? vote : undefined,
    onRetry: () => { setErrorState(null); setRetry(value => value + 1); } };
}
