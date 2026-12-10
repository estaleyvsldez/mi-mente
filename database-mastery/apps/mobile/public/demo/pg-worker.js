// Runs the demo engine off the main thread. The page terminates this worker if a statement exceeds its time limit.
import { createEngine } from './engine.js';

const engine = createEngine();
self.onmessage = async ({ data }) => {
  try {
    const out = data.kind === 'admin' ? await engine.admin(data) : await engine.run(data);
    self.postMessage({ id: data.id, out });
  } catch (e) {
    self.postMessage({ id: data.id, out: { ok: false, error: { sqlstate: null, message: String((e && e.message) || e) } } });
  }
};
engine.ready.then(() => self.postMessage({ ready: true, engine: 'PostgreSQL' }), (e) => self.postMessage({ fatal: String((e && e.message) || e) }));
