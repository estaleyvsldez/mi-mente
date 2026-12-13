import { useCallback, useEffect, useRef, useState } from 'react';
import type { Repository } from '../data/repository';
import { useAppStore } from '../store/appStore';

/**
 * Carga datos del repositorio y los recarga cuando cambian los datos persistidos
 * (dataVersion) o las dependencias indicadas.
 */
export function useRepoData<T>(loader: (repo: Repository) => Promise<T>, deps: unknown[] = []) {
  const repo = useAppStore((s) => s.repo);
  const version = useAppStore((s) => s.dataVersion);
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const loaderRef = useRef(loader);
  loaderRef.current = loader;

  const load = useCallback(async () => {
    if (!repo) return;
    setLoading(true);
    try {
      setData(await loaderRef.current(repo));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [repo, version, ...deps]);

  useEffect(() => {
    load();
  }, [load]);

  return { data, error, loading, reload: load };
}
