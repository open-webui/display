<script lang="ts">
  import mediaFrame from './media.html?raw';
  import portal from '$lib/portal.html?raw';

  let { id, apiKey, scope = '', state: live = '{}', draft, thumbnail = false, ready = $bindable(false), duration = $bindable(null) }: {
    id: number;
    apiKey: string;
    scope?: string;
    state?: string;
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

  let error = $state(false);
  let retry = $state(0);
  let width = $state(0);
  let visible = $state(false);
  let video = $state(false);
  // History polling replaces the list objects even when the revision is unchanged.
  const revision = $derived(id);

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
    const initial = encodeURIComponent(live);
    const headers = { 'X-API-Key': apiKey };
    const controller = new AbortController();
    const { signal } = controller;
    const mediaFiles = new Map<string, Blob>();
    ready = error = false;
    duration = null;
    retry;

    async function load() {
      let content = edited;
      if (content === undefined) {
        const response = await fetch('/portal/history/' + revision + scope, { headers, signal });
        if (!response.ok) throw Error();
        const page = await response.json();
        if (signal.aborted) return;
        content = String(page.content);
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
      html = portal.replace('data-state=""', 'data-state="' + initial + '"') + content;
      srcdoc = files.size ? mediaFrame : html;
      ready = true;
    }
    load().catch(() => { if (!signal.aborted) error = true; });
    return () => controller.abort();
  });
</script>

<div class={['relative grid aspect-video w-full place-items-center overflow-hidden bg-base-50 text-xs text-base-500 shadow-[0_2px_14px_rgb(0_0_0/0.07)] dark:bg-base-950', thumbnail ? 'rounded-md' : 'rounded-xl']}
  {@attach observe} bind:clientWidth={width}>
  {#if video}
    <span aria-hidden="true" class="glyph size-4 mask-[url(iconoir/icons/media-video.svg)]"></span>
  {:else if error && thumbnail}
    <span aria-hidden="true">—</span>
  {:else if error}
    <button class="cursor-pointer rounded-lg p-2" onclick={() => retry++}>Preview unavailable. Retry</button>
  {:else if srcdoc}
    <iframe title={thumbnail ? 'Thumbnail' : 'Screen preview'} sandbox="allow-scripts" {srcdoc} onload={onLoad} tabindex="-1" inert
      class="pointer-events-none absolute left-0 top-0 origin-top-left bg-white"
      style="width:1280px;height:720px;transform:scale({width/1280})"></iframe>
  {:else if !thumbnail}
    <span>Loading…</span>
  {/if}
</div>
