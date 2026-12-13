import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { Repository } from '../data/repository';
import { useAppStore } from '../store/appStore';

interface LoadState<T> {
  key: string | null;
  data: T | null;
  error: string | null;
}

/**
 * Carga datos del repositorio y los recarga cuando cambian los datos persistidos
 * (dataVersion) o las dependencias indicadas (comparadas por valor).
 * Las respuestas obsoletas se descartan para que una carga lenta no pise a una nueva.
 */
export function useRepoData<T>(loader: (repo: Repository) => Promise<T>, deps: unknown[] = []) {
  const repo = useAppStore((s) => s.repo);
  const version = useAppStore((s) => s.dataVersion);
  const [tick, setTick] = useState(0);
  const [state, setState] = useState<LoadState<T>>({ key: null, data: null, error: null });
  const loaderRef = useRef(loader);
  useLayoutEffect(() => {
    loaderRef.current = loader;
  });

  const key = `${version}|${tick}|${JSON.stringify(deps)}`;

  useEffect(() => {
    if (!repo) return;
    let stale = false;
    loaderRef.current(repo).then(
      (data) => {
        if (!stale) setState({ key, data, error: null });
      },
      (e: unknown) => {
        if (!stale) setState((prev) => ({ key, data: prev.data, error: e instanceof Error ? e.message : String(e) }));
      },
    );
    return () => {
      stale = true;
    };
  }, [repo, key]);

  const reload = useCallback(() => setTick((n) => n + 1), []);
  return { data: state.data, error: state.error, loading: state.key !== key, reload };
}
