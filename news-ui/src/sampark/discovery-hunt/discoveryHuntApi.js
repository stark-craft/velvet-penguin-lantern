// Discovery-only requests; a disabled or unavailable optional feature must
// never invalidate Sampark auth or flush the existing news workspace caches.
import { fetchWithTimeout } from '../../shared/api/requestTimeout.js';
import { expectedKnoxPrincipal } from '../auth/samparkIdentity.js';

const BASE = '/viewer/discovery-hunt';
export const HUNT_SIGNAL = 'techaxis:discovery-hunt-signal';
let sriDVisible = false;

async function request(suffix = '', payload) {
  const principal = expectedKnoxPrincipal();
  const res = await fetchWithTimeout(BASE + suffix, {
    method: payload === undefined ? 'GET' : 'POST',
    credentials: 'same-origin', cache: 'no-store',
    // fetchWithTimeout already applies the shared gateway prefix and
    // authenticated document consistency header. Never set a Knox ID here.
    headers: { 'Content-Type': 'application/json' },
    ...(payload === undefined ? {} : { body: JSON.stringify(payload) }),
  }, 10000);
  if (!res.ok) {
    const error = new Error('Discovery Hunt is temporarily unavailable.');
    error.status = res.status;
    throw error;
  }
  const result = await res.json();
  if (principal !== expectedKnoxPrincipal()) throw new Error('Employee session changed.');
  return result;
}

export const openHunt = () => request('/open', {});
export const readHunt = () => request();
export const huntAction = (action, detail = {}) => request('/action', { action, ...detail });
export const replayHunt = () => request('/replay', {});
export const getHuntLeaderboard = () => request('/leaderboard');

export function emitHuntSignal(action, detail = {}) {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(HUNT_SIGNAL, { detail: { action, ...detail } }));
  }
}

export function setSriDVisible(visible) {
  sriDVisible = Boolean(visible);
  if (sriDVisible) emitHuntSignal('sri_d_visited');
}
export const isSriDVisible = () => sriDVisible;
