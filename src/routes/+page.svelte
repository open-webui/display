<script lang="ts">
  import { onMount } from 'svelte';
  import { SvelteMap } from 'svelte/reactivity';
  import { initial, monitorCapture, type Capabilities, type Discovery } from '$lib/capabilities';
  import Application from '$lib/Application.svelte';
  import { report, trustedOrigin, type Layer, type Info } from '$lib/application';
  import Pairing from '$lib/Pairing.svelte';
  import Standby from '$lib/Standby.svelte';
  import ViewerSettings from '$lib/ViewerSettings.svelte';
  import { browserIdentity, defaultSettings, loadSettings, storageKey, type Capture, type Settings } from '$lib/media';
  import { startCapture } from '$lib/capture.svelte';
  import Recording from '$lib/Recording.svelte';

  let screen = $state.raw<Layer>();
  let overlays = $state.raw<Layer[]>([]);
  const timers = new Map<string, number>();
  const applications: Record<string, Application | undefined> = {};
  let origin = $state('');
  // Share only this browser's acknowledged state, without putting values on public SSE.
  const observations = new SvelteMap<string, object>();
  function publish(token: string, state?: object) {
    if (state) observations.set(token, state);
    else observations.delete(token);
  }
  const snapshot = $derived.by(() => {
    const visible = Object.create(null);
    const trusted = Object.create(null);
    for (const layer of screen ? [screen, ...overlays] : overlays) {
      const value = observations.get(layer.token);
      if (!layer.trusted) Object.assign(visible, value);
      Object.assign(trusted, value);
    }
    return {public: visible, trusted};
  });
  let capabilities = $state.raw<Discovery>({capture: {}, sandboxed: initial('unknown'), trusted: initial('disabled')});
  function discover(context: keyof Discovery, value: Partial<Capabilities>) {
    if (JSON.stringify(capabilities[context]) === JSON.stringify(value)) return;
    capabilities = {...capabilities, [context]: value};
    reportViewer();
  }
  let status = $state('Connecting');
  let dark = $state(false);
  let viewerId = $state('');
  let info = $state.raw<Info>();
  let identity = $state('');
  let approved = $state(false);
  let assigned = $state('');
  let cleanupCapture: (() => void) | undefined;

  function ready(name: string) {
    assigned = name;
    approved = true;
    cleanupCapture = monitorCapture(value => discover('capture', value));
    showCursor();
    connectViewer();
  }
  let preferences = $state(defaultSettings());
  let settings = $state<ViewerSettings>()!;
  let active = $state.raw<ReturnType<typeof startCapture>>();
  let reports = Promise.resolve();
  let reportVersion = 0;
  let retry: number | undefined;
  let stream: EventSource;

  function reconnect() {
    stream.close();
    disconnect();
    status = 'Reconnecting';
    cleanupCapture?.();
    cleanupCapture = undefined;
    approved = false;
    clearTimeout(timer);
    idle = false;
    document.documentElement.removeAttribute('data-portal-idle');
  }

  let timer: number;
  let idle = false;
  let lastX: number;
  let lastY: number;

  function openSettings() {
    active?.cancel('cancelled');
    settings.open();
    showCursor();
  }

  async function renameViewer(name: string) {
    if (!viewerId) throw Error('Wait for the viewer to reconnect.');
    const response = await fetch('/viewers/' + viewerId, {
      method: 'POST', redirect: 'error', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'rename', name }), signal: AbortSignal.timeout(10000)
    });
    if (response.status === 409) throw Error('Choose a different viewer name.');
    if (!response.ok) throw Error('Could not rename this viewer. Try again.');
  }

  function endTrusted() {
    // Destroy the browsing context locally, even if the server is unavailable.
    for (const layer of overlays) if (layer.trusted) removeOverlay(layer.token);
    if (screen?.trusted) screen = undefined;
    preferences.trusted = false;
    capabilities = {...capabilities, trusted: initial('disabled')};
  }

  function apply(value: Settings) {
    active?.cancel('cancelled');
    if (!origin || document.hidden) value.trusted = false;
    if (preferences.trusted && (!value.trusted || value.camera.enabled !== preferences.camera.enabled ||
      value.microphone.enabled !== preferences.microphone.enabled ||
      JSON.stringify(value.access) !== JSON.stringify(preferences.access))) {
      endTrusted();
      // A changed allowlist must take effect on a fresh browsing context.
      // Drop previous trusted applications before advertising new grants.
      if (value.trusted) reportViewer();
    }
    if (value.trusted && !preferences.trusted)
      capabilities = {...capabilities, trusted: initial('unknown')};
    preferences = value;
    reportViewer();
  }

  function visibility() {
    if (document.hidden) {
      settings?.dismiss();
      active?.cancel('cancelled');
      endTrusted();
    }
    reportViewer();
  }

  function storage(event: StorageEvent) {
    if (!event.key || event.key === storageKey) apply(loadSettings());
  }

  function removeOverlay(token: string) {
    clearTimeout(timers.get(token));
    timers.delete(token);
    overlays = overlays.filter(layer => layer.token !== token);
  }

  function stopOverlay(token: string) {
    removeOverlay(token);
    void report(viewerId, token, 'stop').catch(() => {});
  }

  function disconnect() {
    clearTimeout(retry);
    reportVersion++;
    reports = Promise.resolve();
    active?.cancel('cancelled');
    endTrusted();
    origin = '';
    timers.forEach(id => clearTimeout(id));
    timers.clear();
    overlays = [];
    observations.clear();
    info = undefined;
    viewerId = '';
    screen = undefined;
  }

  function setIdle(hidden: boolean) {
    if (hidden && (active || preferences.trusted || settings?.isOpen())) {
      timer = window.setTimeout(() => setIdle(true), 3000);
      return;
    }
    idle = hidden;
    document.documentElement.toggleAttribute('data-portal-idle', hidden);
    if (screen) applications[screen.token]?.windowRef()?.postMessage({ portalIdle: hidden }, '*');
  }

  function showCursor(event?: Pick<PointerEvent, 'type' | 'screenX' | 'screenY'>) {
    if (!approved) return;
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
    if (!screen || event.source !== applications[screen.token]?.windowRef()) return;
    if (event.data?.portalPointer) showCursor(event.data.portalPointer);
    if (event.data === 'portal:ready') setIdle(idle);
  }

  function reportViewer() {
    if (!viewerId) return;
    clearTimeout(retry);
    const version = ++reportVersion;
    const client = viewerId;
    const available = !document.hidden && window.isSecureContext && !!navigator.mediaDevices?.getUserMedia;
    const capture = {
      camera: available && preferences.camera.enabled ? capabilities.capture.camera ?? 'unknown' : 'disabled' as const,
      microphone: available && preferences.microphone.enabled ? capabilities.capture.microphone ?? 'unknown' : 'disabled' as const
    };
    const snapshot = {
      capabilities: {
        capture,
        sandboxed: capabilities.sandboxed,
        trusted: preferences.trusted ? capabilities.trusted : initial('disabled')
      },
      name: assigned || preferences.name,
      camera: available && preferences.camera.enabled && capture.camera !== 'denied',
      microphone: available && preferences.microphone.enabled && capture.microphone !== 'denied',
      trusted: !!origin && preferences.trusted && !document.hidden,
      screen: true,
      // Compatibility field for playback support, independent of output permissions.
      speaker: typeof Audio === 'function',
      width: Math.max(1, innerWidth), height: Math.max(1, innerHeight),
      fullscreen: !!document.fullscreenElement || matchMedia('(display-mode: fullscreen)').matches,
      theme: dark ? 'dark' : 'light'
    };
    reports = reports.then(async () => {
      if (client !== viewerId) return;
      const response = await fetch('/viewers/' + client, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...snapshot, identity }), signal: AbortSignal.timeout(10000)
      });
      if (client !== viewerId) return;
      // The server no longer knows this SSE connection. A new stream supplies a fresh ID.
      if ([401, 403, 404, 410].includes(response.status)) return reconnect();
      const id = response.headers.get('X-Viewer-Id')?.trim();
      if (!response.ok || !id) throw Error('Viewer registration failed');
      if (version !== reportVersion) return;
      origin = trustedOrigin(response.headers.get('X-Portal-Trusted-Origin'));
      if (!origin) endTrusted();
      info = { ...snapshot, id, name: assigned || preferences.name };
      status = 'Connected';
    }).catch(() => {
      if (version !== reportVersion) return;
      status = 'Reconnecting';
      retry = window.setTimeout(reportViewer, 2000);
    });
  }

  function connectViewer() {
    stream = new EventSource('/events?viewer=true&register=true');
    stream.onerror = reconnect;
    stream.addEventListener('unpaired', reconnect);
    stream.addEventListener('viewer', event => {
      assigned = JSON.parse(event.data).name;
      if (info) info = { ...info, name: assigned };
    });
    stream.addEventListener('media', event => {
      active?.cancel();
      const job: Capture | null = JSON.parse(event.data);
      if (!job || !viewerId) return;
      active = startCapture(viewerId, job, preferences, () => active = undefined);
      if (document.hidden || !window.isSecureContext || settings.isOpen()) active.cancel('denied');
      showCursor();
    });
    stream.addEventListener('overlay', event => {
      const layer: Layer = JSON.parse(event.data);
      const old = overlays.find(item => item.id === layer.id);
      if (old) removeOverlay(old.token);
      if (layer.content === null || (layer.trusted && !preferences.trusted)) return;
      overlays = [...overlays, layer];
      if (layer.duration && layer.duration * 1000 <= 2147483647)
        timers.set(layer.token, window.setTimeout(() => removeOverlay(layer.token), layer.duration * 1000));
    });
    stream.addEventListener('overlay-data', event => {
      const {id, data} = JSON.parse(event.data);
      overlays = overlays.map(item => item.id === id ? {...item, data} : item);
    });
    stream.onmessage = event => {
      if (viewerId !== event.lastEventId) {
        viewerId = event.lastEventId;
        reportViewer();
      }
      const layer = JSON.parse(event.data);
      screen = layer.content === null || (layer.trusted && !preferences.trusted) ? undefined : layer;
    };
    stream.addEventListener('data', event => {
      if (screen) screen = { ...screen, data: JSON.parse(event.data) };
    });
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

    identity = browserIdentity();
    preferences = loadSettings();
    let resizeTimer: number;
    function resize() {
      clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(reportViewer, 100);
    }
    window.addEventListener('resize', resize);
    function pageHide() {
      disconnect();
      stream?.close();
    }
    function pageShow(event: PageTransitionEvent) {
      if (event.persisted) location.reload();
    }
    window.addEventListener('pageshow', pageShow);
    window.addEventListener('pagehide', pageHide);
    window.addEventListener('storage', storage);
    document.addEventListener('visibilitychange', visibility);
    document.addEventListener('fullscreenchange', reportViewer);
    return () => {
      stream?.close();
      cleanupCapture?.();
      disconnect();
      window.removeEventListener('pageshow', pageShow);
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
<svelte:head>
  <title>Portal</title>
  <link rel="manifest" href="/manifest.webmanifest" />
  <link rel="apple-touch-icon" href="/pwa/icon-192.png" />
</svelte:head>

{#if !approved}
  {#if identity}<Pairing {identity} name={preferences.name} {ready} />{/if}
{:else if !screen || !info}
  <Standby {status} {dark} trusted={preferences.trusted} {toggleTheme} {openSettings} />
{/if}
{#if info}
  {#each screen ? [screen, ...overlays] : overlays as layer (layer.token)}
    {#if !layer.trusted || (origin && preferences.trusted && info.trusted)}
      <Application bind:this={applications[layer.token]} {layer} client={viewerId} viewer={info} settings={preferences} {publish}
        snapshot={layer.trusted ? snapshot.trusted : snapshot.public} {origin} />
    {/if}
  {/each}
{/if}

{#if approved}
<ViewerSettings {assigned} {renameViewer} bind:this={settings} settings={preferences} {overlays} {stopOverlay} {apply} {origin} {discover} {capabilities} theme={dark ? 'dark' : 'light'} />
{/if}

{#if active}
  <Recording session={active} />
{/if}
{#if screen && info}
  <button class={["control live-settings fixed top-4 right-4 z-20 bg-white/90 shadow-sm dark:bg-neutral-900/90 pointer-coarse:size-7 pointer-coarse:before:absolute pointer-coarse:before:-inset-1.5", (preferences.trusted || active) && "sensing"]}
    onclick={openSettings} aria-label="Viewer settings" title={preferences.trusted ? 'Trusted mode active · Viewer settings' : 'Viewer settings'}>
    <span aria-hidden="true" class="glyph size-4 mask-[url(iconoir/icons/settings.svg)]"></span>
    {#if preferences.trusted}<span class="trust-indicator pointer-coarse:top-0 pointer-coarse:end-0"><span class="sr-only">Trusted mode active</span></span>{/if}
  </button>
{/if}

<style>
  :global(:root[data-portal-idle]) .live-settings:not(.sensing):not(:focus-visible) { opacity: 0 }
</style>
