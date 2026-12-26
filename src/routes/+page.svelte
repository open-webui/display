<script lang="ts">
  import { onMount } from 'svelte';
  import cursor from '$lib/cursor.html?raw';
  import Standby from '$lib/Standby.svelte';

  let html = $state<string | null>(null);
  let revision = $state(0);
  let status = $state('Connecting');
  let dark = $state(false);
  let frame = $state<HTMLIFrameElement>();
  let timer: number;
  let idle = false;
  let lastX: number;
  let lastY: number;

  function setIdle(hidden: boolean) {
    idle = hidden;
    document.documentElement.toggleAttribute('data-display-idle', hidden);
    frame?.contentWindow?.postMessage({ displayIdle: hidden }, '*');
  }

  function showCursor(event?: Pick<PointerEvent, 'type' | 'screenX' | 'screenY'>) {
    if (event) {
      if (event.type === 'pointermove' && event.screenX === lastX && event.screenY === lastY) return;
      lastX = event.screenX;
      lastY = event.screenY;
    }
    if (idle) setIdle(false);
    clearTimeout(timer);
    timer = window.setTimeout(() => setIdle(true), 3000);
  }

  function onMessage(event: MessageEvent) {
    if (!frame || event.source !== frame.contentWindow) return;
    if (event.data?.displayPointer) showCursor(event.data.displayPointer);
    if (event.data === 'display:ready') setIdle(idle);
  }

  function toggleTheme() {
    dark = !dark;
    document.documentElement.classList.toggle('dark', dark);
    try { localStorage.setItem('theme', dark ? 'dark' : 'light'); } catch {}
  }

  onMount(() => {
    if (!navigator.wakeLock) return;
    let lock: WakeLockSentinel | undefined;
    let pending = false;
    let mounted = true;

    async function keepAwake() {
      if (document.hidden || pending || (lock && !lock.released)) return;
      pending = true;
      try {
        lock = await navigator.wakeLock.request('screen');
        if (!mounted || document.hidden) await lock.release();
      } catch {
        // The browser or device may deny the request to save power.
      } finally {
        pending = false;
      }
    }

    keepAwake();
    document.addEventListener('visibilitychange', keepAwake);
    document.addEventListener('fullscreenchange', keepAwake);
    return () => {
      mounted = false;
      document.removeEventListener('visibilitychange', keepAwake);
      document.removeEventListener('fullscreenchange', keepAwake);
      void lock?.release();
    };
  });

  onMount(() => {
    let saved = null;
    try { saved = localStorage.getItem('theme'); } catch {}
    dark = saved ? saved === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
    document.documentElement.classList.toggle('dark', dark);

    showCursor();
    const stream = new EventSource('/events');
    stream.onopen = () => status = 'Connected';
    stream.onerror = () => status = 'Reconnecting';
    stream.onmessage = event => {
      html = JSON.parse(event.data);
      revision++;
    };
    return () => {
      stream.close();
      clearTimeout(timer);
      document.documentElement.removeAttribute('data-display-idle');
    };
  });
</script>

<svelte:window onpointermove={showCursor} onpointerdown={showCursor} onmessage={onMessage} />
<svelte:head><title>Display</title></svelte:head>

{#if html === null}
  <Standby {status} {dark} {toggleTheme} />
{:else}
  {#key revision}
    <iframe class="fixed inset-0 size-full bg-white" title="Agent content"
      bind:this={frame} sandbox="allow-scripts" srcdoc={html + cursor}></iframe>
  {/key}
{/if}
