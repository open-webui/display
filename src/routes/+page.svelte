<script lang="ts">
  import { onMount } from 'svelte';
  import logo from '$lib/open-webui.png';
  import portal from '$lib/portal.html?raw';
  import Standby from '$lib/Standby.svelte';
  import ViewerSettings from '$lib/ViewerSettings.svelte';
  import { defaultSettings, loadSettings, storageKey, type Capture, type Settings } from '$lib/media';
  import { startCapture } from '$lib/capture.svelte';
  import Recording from '$lib/Recording.svelte';

  let html = $state<string | null>(null);
  let overlay = $state<{ content: string } | null>(null);
  let revision = $state(0);
  let status = $state('Connecting');
  let dark = $state(false);
  let frame = $state<HTMLIFrameElement>();
  let viewerId = '';
  let preferences = $state(defaultSettings());
  let settings: ViewerSettings;
  let active = $state.raw<ReturnType<typeof startCapture>>();
  let ready = false;
  let pendingData: object | null = null;
  let timer: number;
  let idle = false;
  let lastX: number;
  let lastY: number;

  function openSettings() {
    active?.cancel('cancelled');
    settings.open();
    showCursor();
  }

  function apply(value: Settings) {
    active?.cancel('cancelled');
    preferences = value;
    reportViewer();
  }

  function visibility() {
    if (document.hidden) active?.cancel('cancelled');
    reportViewer();
  }

  function storage(event: StorageEvent) {
    if (!event.key || event.key === storageKey) apply(loadSettings());
  }

  function setIdle(hidden: boolean) {
    if (hidden && (active || settings?.isOpen())) {
      timer = window.setTimeout(() => setIdle(true), 3000);
      return;
    }
    idle = hidden;
    document.documentElement.toggleAttribute('data-portal-idle', hidden);
    frame?.contentWindow?.postMessage({ portalIdle: hidden }, '*');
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
    if (event.data?.portalPointer) showCursor(event.data.portalPointer);
    if (event.data === 'portal:ready') {
      ready = true;
      setIdle(idle);
      if (pendingData) {
        frame.contentWindow?.postMessage({ portalData: pendingData }, '*');
        pendingData = null;
      }
    }
  }

  function reportViewer() {
    if (!viewerId) return;
    const available = !document.hidden && window.isSecureContext && !!navigator.mediaDevices?.getUserMedia;
    void fetch('/viewers/' + viewerId, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: preferences.name,
        camera: available && preferences.camera.enabled,
        microphone: available && preferences.microphone.enabled,
        width: Math.max(1, innerWidth), height: Math.max(1, innerHeight),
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

    preferences = loadSettings();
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
      active?.cancel();
      viewerId = '';
      status = 'Reconnecting';
    };
    stream.addEventListener('media', event => {
      active?.cancel();
      const job: Capture | null = JSON.parse(event.data);
      if (!job || !viewerId) return;
      active = startCapture(viewerId, job, preferences, () => active = undefined);
      if (document.hidden || !window.isSecureContext || settings.isOpen()) active.cancel('denied');
      showCursor();
    });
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
      html = content === null ? null : portal.replace('__DATA__', encodeURIComponent(JSON.stringify(data))) + content;
      revision++;
    };
    stream.addEventListener('data', event => {
      const data = JSON.parse(event.data);
      if (ready) frame?.contentWindow?.postMessage({ portalData: data }, '*');
      else pendingData = data;
    });
    let resizeTimer: number;
    function resize() {
      clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(reportViewer, 100);
    }
    window.addEventListener('resize', resize);
    function pageHide() {
      active?.cancel('cancelled');
      dismissOverlay();
    }
    window.addEventListener('pagehide', pageHide);
    window.addEventListener('storage', storage);
    document.addEventListener('visibilitychange', visibility);
    document.addEventListener('fullscreenchange', reportViewer);
    return () => {
      stream.close();
      dismissOverlay();
      active?.cancel();
      window.removeEventListener('pagehide', pageHide);
      window.removeEventListener('storage', storage);
      document.removeEventListener('visibilitychange', visibility);
      window.removeEventListener('resize', resize);
      document.removeEventListener('fullscreenchange', reportViewer);
      clearTimeout(resizeTimer);
      clearTimeout(timer);
      document.documentElement.removeAttribute('data-portal-idle');
    };
  });
</script>

<svelte:window onpointermove={showCursor} onpointerdown={showCursor} onmessage={onMessage} />
<svelte:head><title>Portal</title><link rel="icon" href={logo} /></svelte:head>

{#if html === null}
  <Standby {status} {dark} {toggleTheme} {openSettings} />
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

<ViewerSettings bind:this={settings} settings={preferences} {apply} />

{#if active}
  {#key active}
    <Recording session={active} />
  {/key}
{:else if html !== null}
  <button class="control live-settings fixed top-4 right-4 z-20 bg-white/90 shadow-sm dark:bg-neutral-900/90"
    onclick={openSettings} aria-label="Viewer settings" title="Viewer settings">
    <span aria-hidden="true" class="glyph size-4 mask-[url(iconoir/icons/settings.svg)]"></span>
  </button>
{/if}

<style>
  :global(:root[data-portal-idle]) .live-settings:not(:focus-visible) { opacity: 0 }
</style>
