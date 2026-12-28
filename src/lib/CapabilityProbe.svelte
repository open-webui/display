<script lang="ts">
  import { onDestroy, untrack } from 'svelte';
  import { trustedOrigin } from './application';
  import { allowed, controllable, features, initial, permissions, statuses, type Capabilities } from './capabilities';
  import type { Settings } from './media';
  import arrow from 'iconoir/icons/nav-arrow-down.svg?raw';
  import probe from './probe.html?raw';

  let { origin = '', settings, theme, receive, refresh }: {
    origin?: string; settings: Settings; theme: string; refresh: number;
    receive: (value: Capabilities, hasActions: boolean) => void;
  } = $props();
  const host = trustedOrigin(untrack(() => origin));
  const id = crypto.getRandomValues(new Uint32Array(4)).join('-');
  const html = untrack(() => probe.replace('<!--ARROW-->', arrow).replace('__CONFIG__', JSON.stringify({
    id, trusted: !!host, parent: location.origin,
    disabled: features.filter(key => {
      if (key === 'camera' || key === 'microphone') return !settings[key].enabled;
      return controllable(key === 'orientation' ? 'motion' : key) && !allowed(settings, key);
    })
  })));
  let frame = $state<HTMLIFrameElement>();
  let port: MessagePort | undefined;
  let pairing = $state(false);
  let speakerChooser = $state(false);

  function handshake(event: MessageEvent) {
    if (port || event.source !== frame?.contentWindow || event.origin !== (host || 'null')) return;
    if (host && event.data === 'portal:bootstrap') {
      frame.contentWindow?.postMessage({document:html}, host);
      return;
    }
    if (event.data?.probe !== id || !event.ports[0]) return;
    port = event.ports[0];
    port.postMessage({theme});
    port.onmessage = ({data}) => {
      const result = initial('unknown');
      for (const key of features) {
        if (statuses.includes(data?.state?.[key])) result[key] = data.state[key];
      }
      pairing = !!host && data?.pairing === true;
      speakerChooser = !!host && data?.speakerChooser === true;
      receive(result, pairing || speakerChooser);
    };
  }
  $effect(() => {
    const options = {theme, refresh};
    port?.postMessage(options);
  });
  onDestroy(() => port?.close());
</script>

<svelte:window onmessage={handshake} />
<iframe title={host ? 'Device authorization' : 'Sandbox capabilities'} bind:this={frame}
  class={['w-full', pairing && speakerChooser ? 'h-[84px]' : pairing || speakerChooser ? 'h-12' : 'hidden']} sandbox={host ? 'allow-scripts allow-same-origin' : 'allow-scripts'}
  allow={permissions(settings, host)} src={host || undefined} srcdoc={host ? undefined : html}></iframe>
