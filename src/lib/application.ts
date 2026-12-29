import type { Discovery } from './capabilities';

/** One application's state, with the part it published itself for others to read. */
export type LayerState = { state: object; published: object; version: number };
export type Layer = LayerState & {
  content: string;
  updates?: number;
  token: string;
  fileAccess?: string;
  proxyAccess?: string;
  stores?: Record<string, string>;
  trusted: boolean;
  id?: string;
  duration?: number;
};
export type Info = {
  name: string; id: string; camera: boolean; microphone: boolean; speaker: boolean;
  capabilities: Discovery; trusted: boolean; screen: boolean; width: number; height: number; fullscreen: boolean; theme: string;
};

export async function report(client: string, token: string, action: string, value?: unknown) {
  const body = JSON.stringify({token, action, value});
  if (new TextEncoder().encode(body).length > 128 * 1024) throw Error('Message exceeds 128 KiB');
  const response = await fetch('/viewers/' + client, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body, redirect: 'error'
  });
  if (!response.ok) {
    const { detail } = await response.json();
    throw Object.assign(Error(typeof detail === 'string' ? detail : 'Application request failed'), { status: response.status });
  }
  if (response.status !== 204) return response.json();
}

export function trustedOrigin(value: string | null) {
  if (!value || !window.isSecureContext) return '';
  try {
    const url = new URL(value);
    const loopback = url.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(url.hostname);
    if (url.origin !== value || url.hostname === location.hostname || (!loopback && url.protocol !== 'https:')) return '';
    return url.origin;
  } catch {
    return '';
  }
}

export function connect(port: MessagePort, client: string, token: string, publish: (state: LayerState) => object) {
  let closed = false;
  let queue = Promise.resolve();
  let pending = 0;

  function close() {
    closed = true;
    port.close();
  }

  // Each document owns one port. Never accept a viewer ID, layer token or
  // management operation from an application. Serialize updates before results.
  port.onmessage = ({data}) => {
    if (!data || closed) return;
    const {id, action, value} = data;
    if (action === 'close') return close();
    if (!Number.isSafeInteger(id) || !['update', 'resolve', 'reject', 'store'].includes(action)) return;
    if (pending >= 32) return port.postMessage({id, error:'Too many requests'});
    pending++;
    queue = queue.then(async () => {
      if (closed) return;
      try {
        const result = await report(client, token, action, value);
        if (closed) return;
        port.postMessage({id, value: action === 'update' ? publish(result) : result});
      } catch (error) {
        if (!closed) port.postMessage({id, error: error instanceof Error ? error.message : 'Operation failed',
          status: (error as { status?: number })?.status});
      } finally {
        pending--;
      }
    });
  };
  return close;
}
