import { useEffect, useRef } from 'react';
import { sendEngagementIntervals } from '../../news-scrapper/api.js';
import { currentDossier, subscribeDossier } from '../../news-scrapper/utils/dossierTiming.js';
import { ActiveTime, HEARTBEAT_MS, activitySurface } from './activeTime.js';

// One foreground timer per shell, independent of retained page mounts.
export default function useActiveEngagement(principal, pathname) {
  const surface = activitySurface(pathname);
  const surfaceRef = useRef(surface);
  const trackerRef = useRef(null);
  useEffect(() => {
    surfaceRef.current = surface;
    trackerRef.current?.setContext(Date.now(), surface, currentDossier());
  }, [surface]);

  useEffect(() => {
    if (!principal) return undefined;
    let queue = [], sending = false, disposed = false;
    const foreground = () => document.visibilityState === 'visible' && document.hasFocus();
    const model = new ActiveTime({
      now: Date.now(), surface: surfaceRef.current, foreground: foreground(),
      article: currentDossier(),
      emit: interval => { queue.push(interval); queue = queue.slice(-120); },
    });
    trackerRef.current = model;

    const flush = async (keepalive = false) => {
      if ((!keepalive && sending) || !queue.length) return;
      if (!keepalive) sending = true;
      // Short bounded retry window, never persist a telemetry outbox on disk.
      queue = queue.filter(row => row.start_ms >= Date.now() - 300000);
      const batch = queue.splice(0, 16);
      if (!batch.length) { if (!keepalive) sending = false; return; }
      try {
        const response = await sendEngagementIntervals(principal, batch, { keepalive });
        if (!response?.tracked) throw new Error('Engagement store unavailable');
      } catch {
        if (!disposed) queue = [...batch, ...queue].slice(-120);
      } finally {
        if (!keepalive) sending = false;
      }
    };
    const syncVisibility = () => {
      model.setForeground(Date.now(), foreground());
      if (!model.foreground) void flush(true);
    };
    const activity = () => model.interact(Date.now());
    const onContext = article => {
      model.setContext(Date.now(), surfaceRef.current, article);
      if (!article) void flush(); // close is a useful durability boundary
    };
    const unsubscribe = subscribeDossier(onContext);
    const onPageHide = () => {
      model.setForeground(Date.now(), false);
      void flush(true);
    };
    const onPageShow = () => syncVisibility();
    const heartbeat = window.setInterval(() => {
      const now = Date.now();
      if (foreground() !== model.foreground) model.setForeground(now, foreground());
      else model.sample(now);
      void flush();
    }, HEARTBEAT_MS);
    const inputs = ['pointerdown', 'keydown', 'wheel', 'scroll', 'touchstart'];
    inputs.forEach(type => window.addEventListener(type, activity, { passive: true, capture: true }));
    document.addEventListener('visibilitychange', syncVisibility);
    window.addEventListener('focus', syncVisibility);
    window.addEventListener('blur', syncVisibility);
    window.addEventListener('pagehide', onPageHide);
    window.addEventListener('pageshow', onPageShow);
    return () => {
      model.setForeground(Date.now(), false);
      disposed = true;
      void flush(true);
      trackerRef.current = null;
      unsubscribe();
      window.clearInterval(heartbeat);
      inputs.forEach(type => window.removeEventListener(type, activity, true));
      document.removeEventListener('visibilitychange', syncVisibility);
      window.removeEventListener('focus', syncVisibility);
      window.removeEventListener('blur', syncVisibility);
      window.removeEventListener('pagehide', onPageHide);
      window.removeEventListener('pageshow', onPageShow);
    };
  }, [principal]);
}
