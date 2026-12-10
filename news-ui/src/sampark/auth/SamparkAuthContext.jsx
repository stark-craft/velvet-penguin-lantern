import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { clearApiReadCache, getAccessCapabilities, getViewerProfile, logoutCapabilitySession, unlockCapabilitySession } from '../../news-scrapper/api.js';
import { isKnoxMode, verifyIdentityPair, bindVerifiedPrincipal } from './samparkIdentity.js';

import { REQUIRE_SAMPARK_SSO } from '../../shared/deployment.js';

const SamparkAuthContext = createContext(null);

export function SamparkAuthProvider({ children }) {
  const [snapshot, setSnapshot] = useState({ viewer: null, capabilities: [], privilegedSessionActive: false, sessionRole: '', loading: true, error: '' });
  const activePrincipal = useRef('');
  const generation = useRef(0);
  const pending = useRef(null);
  const refresh = useCallback(async () => {
    if (pending.current) return pending.current;
    const ticket = ++generation.current;
    const run = (async () => {
      try {
        // Profile first: establish the legacy cookie before the second request.
        const profile = await getViewerProfile();
        const access = await getAccessCapabilities();
        if (ticket !== generation.current) return;
        const viewer = verifyIdentityPair(profile, access);
        if (REQUIRE_SAMPARK_SSO && viewer.identity_mode !== 'sampark_sso') {
          throw new Error('Open TechAXis through your authenticated Sampark session.');
        }
        if (activePrincipal.current && activePrincipal.current !== viewer.principal) {
          // Drop all mounted views and in-flight caches before a new employee
          // can use this document. Sampark must also reload on account changes.
          clearApiReadCache();
          setSnapshot({ viewer:null, capabilities:[], privilegedSessionActive:false, sessionRole:'', loading:true, error:'' });
          window.location.reload();
          return;
        }
        activePrincipal.current = viewer.principal;
        bindVerifiedPrincipal(viewer);
        setSnapshot({ viewer, capabilities: Array.isArray(access?.capabilities) ? access.capabilities : [],
          privilegedSessionActive: Boolean(access?.privileged_session_active), sessionRole:String(access?.session_role || ''), loading:false, error:'' });
      } catch (error) {
        if (ticket !== generation.current) return;
        clearApiReadCache();
        setSnapshot({ viewer:null, capabilities:[], privilegedSessionActive:false, sessionRole:'', loading:false, error:error?.message || 'Access could not be verified.' });
      }
    })();
    pending.current = run;
    try { await run; } finally { if (pending.current === run) pending.current = null; }
  }, []);

  useEffect(() => {
    const invalid = () => {
      generation.current += 1;
      pending.current = null;
      clearApiReadCache();
      setSnapshot({ viewer:null, capabilities:[], privilegedSessionActive:false, sessionRole:'', loading:false, error:'Employee session expired. Reopen TechAXis from Sampark.' });
    };
    const changed = () => {
      invalid();
      window.location.reload();
    };
    const onFocus = () => { if (document.visibilityState === 'visible') refresh(); };
    refresh();
    window.addEventListener('focus', onFocus);
    window.addEventListener('pageshow', onFocus);
    document.addEventListener('visibilitychange', onFocus);
    window.addEventListener('techaxis:identity-invalid', invalid);
    window.addEventListener('techaxis:sampark-identity-changed', changed);
    return () => {
      generation.current += 1;
      pending.current = null;
      window.removeEventListener('focus', onFocus);
      window.removeEventListener('pageshow', onFocus);
      document.removeEventListener('visibilitychange', onFocus);
      window.removeEventListener('techaxis:identity-invalid', invalid);
      window.removeEventListener('techaxis:sampark-identity-changed', changed);
    };
  }, [refresh]);

  const ssoMode = isKnoxMode(snapshot.viewer?.identity_mode);
  const login = useCallback(async (role, key) => {
    if (ssoMode) throw new Error('Permissions are managed by Knox ID.');
    const cleanKey = String(key || '').trim();
    if (!cleanKey) throw new Error('Enter an access key.');
    await unlockCapabilitySession(role, cleanKey);
    await refresh();
  }, [refresh, ssoMode]);
  const logout = useCallback(async () => {
    if (ssoMode) throw new Error('Sign out through Sampark.');
    await logoutCapabilitySession();
    await refresh();
  }, [refresh, ssoMode]);

  const value = {
    viewer:snapshot.viewer, capabilities:snapshot.capabilities,
    viewerLoading:snapshot.loading, capabilitiesLoading:snapshot.loading,
    privilegedSessionActive:snapshot.privilegedSessionActive, sessionRole:snapshot.sessionRole,
    error:snapshot.error, isPrivileged:snapshot.privilegedSessionActive,
    refresh, login, logout, ssoMode, samparkPrincipal:snapshot.viewer?.knox_id || null,
  };
  return <SamparkAuthContext.Provider value={value}>{children}</SamparkAuthContext.Provider>;
}

export function useSamparkAuth() {
  const ctx = useContext(SamparkAuthContext);
  if (!ctx) throw new Error('useSamparkAuth must be used within SamparkAuthProvider');
  return ctx;
}
export default SamparkAuthContext;
