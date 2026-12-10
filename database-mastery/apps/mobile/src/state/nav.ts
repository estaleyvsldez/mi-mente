import type { useRouter } from 'expo-router';

type Router = ReturnType<typeof useRouter>;

/** Open a map node in its player (lesson or mission). Exams are not built yet and never reach here as "available". */
export function openNode(router: Router, n: { id: string; kind: string }) {
  if (n.kind === 'lesson') router.push(`/lesson/${n.id}`);
  else if (n.kind === 'mission') router.push(`/mission/${n.id}`);
}
