<script lang="ts">
  import { onMount } from 'svelte';
  import display from '$lib/display.html?raw';
  import Standby from '$lib/Standby.svelte';

  let html = $state<string | null>(null);
  let overlay = $state<{ content: string } | null>(null);
  let revision = $state(0);
  let status = $state('Connecting');
  let dark = $state(false);
  let frame = $state<HTMLIFrameElement>();
  let viewerId = '';
  let ready = false;
  let pendingData: object | null = null;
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
    if (event.data === 'display:ready') {
      ready = true;
      setIdle(idle);
      if (pendingData) {
        frame.contentWindow?.postMessage({ displayData: pendingData }, '*');
        pendingData = null;
      }
    }
  }

  function reportViewer() {
    if (!viewerId) return;
    void fetch('/viewers/' + viewerId, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        width: innerWidth, height: innerHeight,
        fullscreen: !!document.fullscreenElement || matchMedia('(display-mode: fullscreen)').matches,
        theme: dark ? 'dark' : 'light'
      })
    }).catch(() => {});
  }

  function toggleTheme() {
    dark = !dark;
    document.documentElement.classList.toggle('dark', dark);
    reportViewer();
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
    const stream = new EventSource('/events?viewer=true');
    let overlayTimer: number;
    function dismissOverlay() {
      clearTimeout(overlayTimer);
      overlay = null;
    }
    stream.onopen = () => status = 'Connected';
    stream.onerror = () => {
      dismissOverlay();
      status = 'Reconnecting';
    };
    stream.addEventListener('overlay', event => {
      dismissOverlay();
      const { content, duration } = JSON.parse(event.data);
      if (content === null) return;
      overlay = { content };
      // Expire locally even if the connection stalls before the server clears it.
      if (duration * 1000 <= 2147483647) overlayTimer = window.setTimeout(dismissOverlay, duration * 1000);
    });
    stream.onmessage = event => {
      if (viewerId !== event.lastEventId) {
        viewerId = event.lastEventId;
        reportViewer();
      }
      const { content, data } = JSON.parse(event.data);
      ready = false;
      pendingData = null;
      html = content === null ? null : display.replace('__DATA__', encodeURIComponent(JSON.stringify(data))) + content;
      revision++;
    };
    stream.addEventListener('data', event => {
      const data = JSON.parse(event.data);
      if (ready) frame?.contentWindow?.postMessage({ displayData: data }, '*');
      else pendingData = data;
    });
    let resizeTimer: number;
    function resize() {
      clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(reportViewer, 100);
    }
    window.addEventListener('resize', resize);
    window.addEventListener('pagehide', dismissOverlay);
    document.addEventListener('fullscreenchange', reportViewer);
    return () => {
      stream.close();
      dismissOverlay();
      window.removeEventListener('pagehide', dismissOverlay);
      window.removeEventListener('resize', resize);
      document.removeEventListener('fullscreenchange', reportViewer);
      clearTimeout(resizeTimer);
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
      bind:this={frame} sandbox="allow-scripts" srcdoc={html}></iframe>
  {/key}
{/if}

{#if overlay}
  {#key overlay}
    <iframe class="pointer-events-none fixed inset-0 z-10 size-full bg-transparent scheme-light-dark" title="Agent overlay"
      sandbox="allow-scripts" inert srcdoc={'<!doctype html><meta name="color-scheme" content="light dark">' + overlay.content}></iframe>
  {/key}
{/if}
