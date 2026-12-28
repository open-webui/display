<script lang="ts">
  import { onDestroy, untrack } from 'svelte';
  import portal from './portal.html?raw';
  import { permissions } from './capabilities';
  import type { Settings } from './media';
  import { connect, trustedOrigin, type Info, type Layer } from './application';

  let { client, layer, viewer, snapshot, origin, settings, publish }: {
    client: string; layer: Layer; viewer: Info; snapshot: object; origin: string; settings: Settings;
    publish: (token: string, state?: object) => void;
  } = $props();

  let frame = $state<HTMLIFrameElement>();
  let port: MessagePort | undefined;
  let disconnect: (() => void) | undefined;
  let booted = false;
  const channel = crypto.getRandomValues(new Uint32Array(4)).join('-');
  const initial = untrack(() => layer);
  const overlay = initial.id !== undefined;
  const host = initial.trusted ? trustedOrigin(untrack(() => origin)) : '';
  const encode = (value: unknown) => encodeURIComponent(JSON.stringify(value));
  // Limit sandbox access to media attached to this running application.
  const proxied = initial.proxyAccess
    ? initial.content.replace(/(["'`])\/proxy\?/g, (_, quote) => quote + '/proxy?access=' + initial.proxyAccess + '&')
    : initial.content;
  const content = initial.fileAccess ? proxied.replace(
    /(["'`])(\/files\/[^/?"'`#<>()\r\n]+)(\?|(?![^"'`#]))/g,
    (_, quote, path, query) => quote + path + '?access=' + initial.fileAccess + (query ? '&' : '')
  ) : proxied;
  const html = portal.replace('<!--THEME-->', overlay ? '<meta name="color-scheme" content="light dark">' : '')
    .replace('__DATA__', encode(initial.data))
    .replace('data-viewer=""', 'data-viewer="' + encode(untrack(() => viewer)) + '"')
    .replace('data-state=""', 'data-state="' + encode(untrack(() => snapshot)) + '"')
    .replace('data-channel=""', 'data-channel="' + channel + '"')
    .replace('data-parent=""', 'data-parent="' + location.origin + '"') + content;

  function handshake(event: MessageEvent) {
    if (port || event.source !== frame?.contentWindow || event.origin !== (host || 'null')) return;
    if (host && event.data === 'portal:bootstrap' && !booted) {
      booted = true;
      frame.contentWindow?.postMessage({document: html}, host);
      return;
    }
    if (event.data?.portalConnect !== channel || !event.ports[0]) return;
    port = event.ports[0];
    disconnect = connect(port, client, initial.token, state => publish(initial.token, state));
    port.postMessage({state: snapshot});
    port.postMessage({viewer});
    if (layer !== initial) port.postMessage({data: layer.data});
  }

  $effect(() => {
    const value = viewer;
    port?.postMessage({viewer: value});
  });
  $effect(() => {
    const value = snapshot;
    port?.postMessage({state: value});
  });
  $effect(() => {
    const value = layer;
    if (value !== initial) port?.postMessage({data: value.data});
  });

  export function windowRef() { return frame?.contentWindow; }
  onDestroy(() => {
    disconnect?.();
    publish(initial.token);
  });
</script>

<svelte:window onmessage={handshake} />
{#if !initial.trusted || host}
  <iframe bind:this={frame}
    sandbox={host ? 'allow-scripts allow-same-origin' : 'allow-scripts'}
    allow={permissions(settings, host)}
    src={host || undefined} srcdoc={host ? undefined : html}
    title={overlay ? 'Agent overlay' : 'Agent content'} inert={overlay}
    class={['fixed inset-0 size-full', overlay ? 'pointer-events-none z-10 bg-transparent scheme-light-dark' : 'bg-white']}></iframe>
{/if}
