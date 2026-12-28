import { capture, type Capture, type Settings } from './media';

function reason(error: unknown): string {
  if (error instanceof DOMException) {
    if (error.name === 'NotAllowedError' || error.name === 'SecurityError') return 'denied';
    if (error.name === 'NotFoundError' || error.name === 'OverconstrainedError') return 'unavailable';
    if (error.name === 'NotReadableError') return 'busy';
  }
  return 'failed';
}

export function startCapture(client: string, job: Capture, settings: Settings, done: () => void) {
  let sending = $state(false);
  const controller = new AbortController();
  const { signal } = controller;
  const url = '/viewers/' + client + '/media';
  const headers = { 'X-Portal-Token': job.token };
  const timer = window.setTimeout(() => cancel('timeout'), ((job.duration ?? 5) + 10) * 1000);

  function cancel(error?: string) {
    if (signal.aborted) return;
    clearTimeout(timer);
    controller.abort();
    if (error) {
      void fetch(url, {
        method: 'POST', redirect: 'error', keepalive: true,
        headers: { ...headers, 'X-Portal-Error': error }
      }).catch(() => {});
    }
    done();
  }

  async function run() {
    try {
      const body = await capture(job, settings, signal);
      sending = true;
      signal.throwIfAborted();
      await fetch(url, { method: 'POST', redirect: 'error', body, headers, signal });
      cancel();
    } catch (error) {
      cancel(reason(error));
    }
  }
  void run();
  return { job, cancel, get sending() { return sending; } };
}
