import type { useRouter } from 'expo-router';

type Router = ReturnType<typeof useRouter>;

/** Open a map node in its player: lesson, mission or exam. */
export function openNode(router: Router, n: { id: string; kind: string }) {
  if (n.kind === 'lesson') router.push(`/lesson/${n.id}`);
  else if (n.kind === 'mission') router.push(`/mission/${n.id}`);
  else if (n.kind === 'exam') router.push(`/exam/${n.id}`);
}
