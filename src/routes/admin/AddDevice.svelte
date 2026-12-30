<script lang="ts">
  import { tick } from 'svelte';

  let { apiKey, pending }: { apiKey: string; pending: number } = $props();

  type CastDevice = { id: string; name: string; model: string; device?: string | null };
  type Info = { available: boolean; reason: string | null; url: string; qr: string };
  const sizes = ['1920×1080', '1280×720', '800×480', '480×320', '320×240'];

  let dialog = $state<HTMLDialogElement>()!;
  let step = $state<'choose' | 'browser' | 'picture' | 'cast' | 'link' | 'key' | 'secret'>('choose');
  let info = $state<Info>();
  let found = $state<CastDevice[]>();
  let target = $state<CastDevice>();
  let name = $state('');
  let size = $state(sizes[2]);
  let width = $state(800);
  let height = $state(480);
  let theme = $state('dark');
  let touch = $state(false);
  let url = $state('');
  let copied = $state(false);
  let busy = $state(false);
  let error = $state('');
  let search = 0;

  const address = $derived(step === 'link' || step === 'secret' ? url : info?.url ?? '');
  const local = $derived(/^https?:\/\/(localhost|127\.|\[::1\])/.test(address));
  const titles = { choose: 'Add device', browser: 'Open in a browser', picture: 'Create image link', cast: 'Show on Google Cast', link: 'Image link created', key: 'Create device key', secret: 'Device key created' };

  async function api(path: string, body?: object, base = '/admin/screens') {
    const response = await fetch(base + path, {
      method: body ? 'POST' : 'GET', redirect: 'error', headers: { 'X-API-Key': apiKey, 'Content-Type': 'application/json' },
      body: body && JSON.stringify(body)
    });
    const result = await response.json();
    if (!response.ok) throw Error(typeof result.detail === 'string' ? result.detail : 'Check the entered details.');
    return result;
  }

  function go(next: typeof step) {
    step = next;
    copied = false;
    error = '';
    void tick().then(() => dialog.querySelector<HTMLElement>('[data-focus]')?.focus());
  }

  export function open() {
    go('choose');
    info = undefined;
    name = '';
    target = undefined;
    touch = false;
    dialog.showModal();
    void load();
  }

  export function showLink(label: string, value: string) {
    name = label;
    url = value;
    copied = false;
    go('link');
    if (!dialog.open) dialog.showModal();
  }

  export function showKey(label: string, value: string) {
    showLink(label, value);
    step = 'secret';
  }

  async function load() {
    try {
      info = await api('');
      if (info?.available) await find();
    } catch (e) {
      error = e instanceof Error ? e.message : 'Could not load screens.';
    }
  }

  async function find() {
    const current = ++search;
    found = undefined;
    try {
      const result = await api('/cast');
      if (current === search) found = result;
    } catch {
      if (current === search) found = [];
    }
  }

  function choose(item: CastDevice) {
    target = item;
    name = item.name;
    go('cast');
  }

  async function create() {
    if (busy) return;
    busy = true;
    error = '';
    if (step === 'cast' && target?.device) {
      try {
        await api('/' + target.device + '/show', {});
        dialog.close();
      } catch (e) {
        error = e instanceof Error ? e.message : 'Could not reach the device.';
      } finally {
        busy = false;
      }
      return;
    }
    if (step === 'key') {
      try {
        const result = await api('', { name: name.trim() }, '/admin/devices');
        showKey(result.name, result.key);
      } catch (e) {
        error = e instanceof Error ? e.message : 'Could not add the device.';
      } finally {
        busy = false;
      }
      return;
    }
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone ?? '';
    const [w, h] = size === 'custom' ? [width, height] : size.split('×').map(Number);
    try {
      const result = await api('', step === 'cast' && target
        ? { name: name.trim(), cast: target.id, image: { width: 1920, height: 1080, theme: 'dark', timezone } }
        : { name: name.trim(), image: { width: w, height: h, theme, timezone, input: touch } });
      if (result.error) {
        // It is saved now, so trying again must not add it twice.
        if (target) target.device = result.id;
        error = result.error + '. It’s saved in Devices, so you can also try later.';
      } else if (result.url) showLink(result.name, result.url);
      else dialog.close();
    } catch (e) {
      error = e instanceof Error ? e.message : 'Could not add the device.';
    } finally {
      busy = false;
    }
  }

  async function copy() {
    try { await navigator.clipboard.writeText(address); copied = true; }
    catch { dialog.querySelector('input')?.select(); error = 'Select and copy it manually.'; }
  }
</script>

{#snippet row(icon: string, title: string, detail: string, action: () => void, disabled = false)}
  <button type="button" class="setting-row w-[calc(100%+1rem)] text-start" {disabled} onclick={action}>
    <span class={['glyph', icon]}></span>
    <span class="min-w-0 flex-1 truncate">{title}</span>
    <span class="max-w-1/2 truncate text-[11px] text-base-500">{detail}</span>
  </button>
{/snippet}

{#snippet hint()}
  {#if local}<p class="mt-2 text-xs text-base-600 dark:text-base-400">On other devices, replace {new URL(address).hostname} with this server’s network address.</p>{/if}
{/snippet}

{#snippet copyField(label: string)}
  <div class="flex items-center gap-1">
    <input readonly aria-label={label} class="field min-w-0 flex-1 font-mono" value={address} onclick={e => e.currentTarget.select()} />
    <button data-focus type="button" aria-label={copied ? 'Copied' : 'Copy ' + label.toLowerCase()} class="icon" onclick={copy}>
      {#if copied}<span class="glyph mask-[url(iconoir/icons/check.svg)]"></span>
      {:else}<span class="glyph mask-[url(iconoir/icons/copy.svg)]"></span>{/if}
    </button>
  </div>
  {@render hint()}
{/snippet}

<dialog bind:this={dialog} aria-labelledby="add-device-title" class="panel" oncancel={e => { if (busy) e.preventDefault(); }}
  onclose={() => { search++; url = ''; }}>
  <form onsubmit={e => { e.preventDefault(); if (step === 'cast' || step === 'picture' || step === 'key') void create(); else dialog.close(); }}>
    <div class="mb-2 flex items-center justify-between">
      <h2 class="text-xs text-base-600 dark:text-base-400" id="add-device-title">{titles[step]}</h2>
      <button type="button" class="icon" aria-label="Close" disabled={busy} onclick={() => dialog.close()}>
        <span class="glyph size-4 mask-[url(iconoir/icons/xmark.svg)]"></span>
      </button>
    </div>

    {#if step === 'choose'}
      {@render row('mask-[url(iconoir/icons/web-window.svg)]', 'Browser', 'Phone, tablet, computer', () => go('browser'), !info)}
      {@render row('mask-[url(iconoir/icons/media-image.svg)]', 'Image link', 'ESP32, e-ink, photo frame', () => go('picture'), !info?.available)}
      {@render row('mask-[url(iconoir/icons/cpu.svg)]', 'No screen', 'Button, sensor, light, script', () => go('key'))}
      {#if info?.available}
        <section aria-labelledby="cast-heading" class="mt-4 text-xs">
          <div class="mb-1 flex items-center justify-between text-base-600 dark:text-base-400">
            <h3 id="cast-heading">Google Cast</h3>
            <button type="button" class="icon -my-1" aria-label="Search again" disabled={!found} onclick={find}>
              <span class={['glyph size-3 mask-[url(iconoir/icons/refresh.svg)]', !found && 'motion-safe:animate-spin']}></span>
            </button>
          </div>
          <div aria-live="polite">
            {#each found as item (item.id)}
              {@render row('mask-[url(iconoir/icons/chromecast.svg)]', item.name, item.device ? 'Added' : item.model, () => choose(item), !!item.device)}
            {:else}
              <p class="text-base-500">{found ? 'No devices found on this server’s network.' : 'Searching…'}</p>
            {/each}
          </div>
        </section>
      {:else if info}
        <p class="mt-3 text-xs text-base-600 dark:text-base-400">{info.reason}</p>
      {/if}
    {:else if step === 'browser' && info}
      <p class="text-xs text-base-600 dark:text-base-400">Open Portal on the device, then approve its code in Devices.</p>
      {#if !local}<img src={info.qr} alt="QR code for this address" class="my-3 aspect-square w-full rounded-2xl dark:bg-base-100" />{/if}
      <button data-focus type="button" class={['setting-row w-[calc(100%+1rem)] text-start', local && 'mt-3']} aria-label={copied ? 'Copied' : 'Copy address'} onclick={copy}>
        <span class="glyph mask-[url(iconoir/icons/link.svg)]"></span>
        <span class="min-w-0 flex-1 truncate select-text">{address}</span>
        {#if copied}<span class="glyph mask-[url(iconoir/icons/check.svg)]"></span>
        {:else}<span class="glyph mask-[url(iconoir/icons/copy.svg)]"></span>{/if}
      </button>
      {@render hint()}
      {#if pending}<p role="status" class="mt-3 text-xs">A device is waiting for approval.</p>{/if}
    {:else if step === 'cast' || step === 'picture' || step === 'key'}
      <input data-focus class="block h-7 w-full bg-transparent text-sm font-medium outline-hidden placeholder:text-base-400 dark:placeholder:text-base-600"
        aria-label="Device name" placeholder="Device name" maxlength="64" required readonly={step === 'cast' && !!target?.device} bind:value={name} autocomplete="off" />
      {#if step === 'cast'}
        <p class="mt-2 text-xs text-base-600 dark:text-base-400">Replaces what’s on {target?.name} now. Shows still pictures, without sound or video.</p>
      {:else if step === 'key'}
        <p class="mt-2 text-xs text-base-600 dark:text-base-400">Creates a key that lets a board or script share its state with your agents. The key can’t do anything else.</p>
      {:else}
        <label class="setting-row relative mt-3 cursor-pointer">
          <span class="glyph mask-[url(iconoir/icons/scale-frame-enlarge.svg)]"></span>
          <span class="flex-1">Size</span>
          <select class="h-7 cursor-pointer appearance-none bg-transparent pe-5 text-end text-base-600 dark:text-base-400 dark:scheme-dark" bind:value={size}>
            {#each sizes as item (item)}<option>{item}</option>{/each}
            <option value="custom">Custom</option>
          </select>
          <span class="glyph pointer-events-none absolute end-2 mask-[url(iconoir/icons/nav-arrow-down.svg)]"></span>
        </label>
        {#if size === 'custom'}
          <div class="mt-1 mb-1 flex gap-1.5">
            <input class="field min-w-0 flex-1" type="number" min="64" max="3840" required aria-label="Width" bind:value={width} />
            <input class="field min-w-0 flex-1" type="number" min="64" max="2160" required aria-label="Height" bind:value={height} />
          </div>
        {/if}
        <label class="setting-row relative cursor-pointer">
          <span class="glyph mask-[url(iconoir/icons/half-moon.svg)]"></span>
          <span class="flex-1">Theme</span>
          <select class="h-7 cursor-pointer appearance-none bg-transparent pe-5 text-end text-base-600 dark:text-base-400 dark:scheme-dark" bind:value={theme}>
            <option value="dark">Dark</option>
            <option value="light">Light</option>
          </select>
          <span class="glyph pointer-events-none absolute end-2 mask-[url(iconoir/icons/nav-arrow-down.svg)]"></span>
        </label>
        <label class="setting-row relative cursor-pointer">
          <span class="glyph mask-[url(iconoir/icons/cursor-pointer.svg)]"></span>
          <span class="flex-1">Touch and buttons</span>
          <select class="h-7 cursor-pointer appearance-none bg-transparent pe-5 text-end text-base-600 dark:text-base-400 dark:scheme-dark" bind:value={touch}>
            <option value={false}>Off</option>
            <option value={true}>On</option>
          </select>
          <span class="glyph pointer-events-none absolute end-2 mask-[url(iconoir/icons/nav-arrow-down.svg)]"></span>
        </label>
      {/if}
    {:else if step === 'link'}
      <p class="mb-2 text-xs">Copy this link now. It won’t be shown again. Anyone with it can see this screen.</p>
      {@render copyField('Link')}
    {:else if step === 'secret'}
      <p class="mb-2 text-xs">Copy this key for {name} now. It won’t be shown again.</p>
      {@render copyField('Key')}
      <p class="mt-2 text-xs text-base-600 dark:text-base-400">Send it as <code>X-API-Key</code> to <code>POST /portal/state</code>. <a class="underline" target="_blank" rel="noopener" href="https://github.com/open-webui/portal/blob/main/GUIDE.md#devices-without-a-screen">See examples</a></p>
    {/if}

    {#if error}<p role="alert" class="mt-3 text-xs">{error}</p>{/if}
    {#if step !== 'choose'}
      <div class="mt-4 flex justify-end gap-1.5">
        {#if step !== 'link' && step !== 'secret'}<button type="button" class="secondary" disabled={busy} onclick={() => go('choose')}>Back</button>{/if}
        <button class="primary" disabled={busy || ((step === 'cast' || step === 'picture' || step === 'key') && !name.trim())}>
          {step === 'cast' ? busy ? 'Connecting…' : target?.device ? 'Try again' : 'Show Portal' : step === 'picture' || step === 'key' ? 'Create' : 'Done'}
        </button>
      </div>
    {/if}
  </form>
</dialog>
