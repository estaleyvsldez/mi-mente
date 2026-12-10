import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import { api, loadTokens, setLogoutHandler, setTokens } from '../api/client';
import { DEMO, restore } from '../api/demo/local';
import type { Profile } from '../api/types';

type Session = {
  ready: boolean;
  signedIn: boolean;
  profile: Profile | null;
  signIn: (t: { access_token: string; refresh_token: string }) => Promise<void>;
  signOut: () => Promise<void>;
  reload: () => Promise<Profile | null>;
};

const Ctx = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [profile, setProfile] = useState<Profile | null>(null);

  const reload = useCallback(async () => {
    try {
      const p = await api.me();
      setProfile(p);
      return p;
    } catch {
      return null;
    }
  }, []);

  const signOut = useCallback(async () => {
    await setTokens(null);
    setSignedIn(false);
    setProfile(null);
  }, []);

  useEffect(() => {
    setLogoutHandler(() => {
      setSignedIn(false);
      setProfile(null);
    });
    (async () => {
      // Demo build: progress saved in the viewer's store brings the player straight back, even if the browser forgot the session.
      if (DEMO && (await restore()) && !(await loadTokens())) await setTokens({ access_token: 'demo', refresh_token: 'demo' });
      if (await loadTokens()) {
        const p = await reload();
        setSignedIn(p != null);
      }
      setReady(true);
    })();
  }, [reload]);

  const signIn = useCallback(
    async (t: { access_token: string; refresh_token: string }) => {
      await setTokens(t);
      setSignedIn(true);
      await reload();
    },
    [reload],
  );

  const value = useMemo(() => ({ ready, signedIn, profile, signIn, signOut, reload }), [ready, signedIn, profile, signIn, signOut, reload]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession() {
  const s = useContext(Ctx);
  if (!s) throw new Error('useSession outside provider');
  return s;
}
