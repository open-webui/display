<script lang="ts">
  import { untrack } from 'svelte';
  import mediaFrame from './media.html?raw';
  import portal from '$lib/portal.html?raw';

  let { id, apiKey, scope = '', state: live = '{}', stores = {}, draft, thumbnail = false, ready = $bindable(false), duration = $bindable(null) }: {
    id: number;
    apiKey: string;
    scope?: string;
    state?: string;
    stores?: Record<string, { id: string; rev: string }>;
    draft?: string;
    thumbnail?: boolean;
    ready?: boolean;
    duration?: number | null;
  } = $props();

  let srcdoc = $state('');
  let html = '';
  let files = new Map<string, Blob>();

  function onLoad(event: Event) {
    if (!files.size) return;
    const frame = event.currentTarget as HTMLIFrameElement;
    frame.contentWindow?.postMessage({ html, files }, '*');
    files = new Map();
  }

  let frame = $state<HTMLIFrameElement>();
  let port = $state.raw<MessagePort>();
  let channel = '';

  // The same handshake as the viewer, but previews can only read.
  function handshake(event: MessageEvent) {
    if (port || !channel || event.source !== frame?.contentWindow || event.data?.portalConnect !== channel || !event.ports[0]) return;
    const opened = event.ports[0];
    opened.onmessage = async ({ data: { id, action, value } }) => {
      if (!Number.isSafeInteger(id)) return;
      try {
        const store = action === 'store' && value?.method === 'get' && Object.hasOwn(stores, value.store) && stores[value.store];
        if (!store) throw Object.assign(Error('Unavailable in preview'), { status: 403 });
        const response = await fetch('/stores/' + store.id, { headers: { 'X-API-Key': apiKey }, redirect: 'error' });
        if (!response.ok) throw Object.assign(Error('Store unavailable'), { status: response.status });
        const rev = response.headers.get('ETag')?.match(/\d+/)?.[0] ?? store.rev;
        opened.postMessage({ id, value: { data: await response.json(), rev } });
      } catch (error) {
        const { message, status } = error as Error & { status?: number };
        opened.postMessage({ id, error: message, status });
      }
    };
    port = opened;
  }

  $effect(() => {
    port?.postMessage({ state: JSON.parse(live), notify: true });
  });
  const versions = $derived(JSON.stringify(stores));
  $effect(() => {
    port?.postMessage({ stores: Object.keys(JSON.parse(versions)) });
  });

  let error = $state(false);
  let retry = $state(0);
  let width = $state(0);
  let visible = $state(false);
  let video = $state(false);
  // History polling replaces the list objects even when the revision is unchanged.
  const revision = $derived(id);
  // Data reaches the running page. Only different attachments need a reload.
  const attached = $derived(JSON.stringify(Object.fromEntries(Object.keys(stores).map(alias => [alias, 'read']))));

  function observe(node: HTMLElement) {
    if (!thumbnail) return;
    const observer = new IntersectionObserver(([entry]) => visible = entry.isIntersecting);
    observer.observe(node);
    return () => observer.disconnect();
  }

  $effect(() => {
    srcdoc = html = '';
    files.clear();
    video = false;
    if (thumbnail && !visible) return;
    const edited = draft;
    const initial = encodeURIComponent(untrack(() => live));
    const aliases = encodeURIComponent(attached);
    const headers = { 'X-API-Key': apiKey };
    const controller = new AbortController();
    const { signal } = controller;
    const mediaFiles = new Map<string, Blob>();
    ready = error = false;
    duration = null;
    retry;

    async function load() {
      let content = edited;
      // A draft needs the saved screen only for its proxy access.
      if (content === undefined || (revision && content.includes('/proxy?'))) {
        const response = await fetch('/portal/history/' + revision + scope, { headers, signal });
        if (!response.ok) throw Error();
        const page = await response.json();
        if (signal.aborted) return;
        content ??= String(page.content);
        const access = response.headers.get('X-Proxy-Access');
        if (access) content = content.replace(/(["'`])\/proxy\?/g, (_, quote) => quote + '/proxy?access=' + access + '&');
        duration = page.duration;
      }

      // Browsing the strip should never download a whole movie.
      if (thumbnail && /<video\b|\/files\/[^"'<>]+\.mp4\b/i.test(content)) {
        video = true;
        return;
      }

      // Saved media may be private. Never pass the API key into the sandbox.
      for (const [, path] of content.matchAll(/["'](\/files\/[^/"'?#<>]+)["']/g)) {
        if (mediaFiles.has(path)) continue;
        const media = await fetch(path, { headers, signal, redirect: 'error' });
        if (!media.ok) throw Error();
        const file = await media.blob();
        if (signal.aborted) return;
        mediaFiles.set(path, file);
      }
      if (signal.aborted) return;
      files = mediaFiles;
      channel = crypto.getRandomValues(new Uint32Array(4)).join('-');
      html = portal.replace('data-state=""', 'data-state="' + initial + '"')
        .replace('data-stores=""', 'data-stores="' + aliases + '"')
        .replace('data-channel=""', 'data-channel="' + channel + '"')
        .replace('data-parent=""', 'data-parent="' + location.origin + '"') + content;
      srcdoc = files.size ? mediaFrame : html;
      ready = true;
    }
    load().catch(() => { if (!signal.aborted) error = true; });
    return () => {
      controller.abort();
      port?.close();
      port = undefined;
      channel = '';
    };
  });
</script>

<svelte:window onmessage={handshake} />

<div class={['relative grid aspect-video w-full place-items-center overflow-hidden bg-base-50 text-xs text-base-500 shadow-[0_2px_14px_rgb(0_0_0/0.07)] dark:bg-base-950', thumbnail ? 'rounded-md' : 'rounded-xl']}
  {@attach observe} bind:clientWidth={width}>
  {#if video}
    <span aria-hidden="true" class="glyph size-4 mask-[url(iconoir/icons/media-video.svg)]"></span>
  {:else if error && thumbnail}
    <span aria-hidden="true">—</span>
  {:else if error}
    <button class="cursor-pointer rounded-lg p-2" onclick={() => retry++}>Preview unavailable. Retry</button>
  {:else if srcdoc}
    <iframe bind:this={frame} title={thumbnail ? 'Thumbnail' : 'Screen preview'} sandbox="allow-scripts" {srcdoc} onload={onLoad} tabindex="-1" inert
      class="pointer-events-none absolute left-0 top-0 origin-top-left bg-white"
      style="width:1280px;height:720px;transform:scale({width/1280})"></iframe>
  {:else if !thumbnail}
    <span>Loading…</span>
  {/if}
</div>
