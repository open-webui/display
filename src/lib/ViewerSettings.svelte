<script lang="ts">
  import { defaultSettings, device, storageKey, type Input, type Settings } from './media';

  let { settings, apply }: { settings: Settings; apply: (value: Settings) => void } = $props();
  const inputs = [
    { key: 'camera', title: 'Camera', kind: 'videoinput' },
    { key: 'microphone', title: 'Microphone', kind: 'audioinput' }
  ] as const;
  let dialog: HTMLDialogElement;
  let draft = $state(defaultSettings());
  let devices = $state<MediaDeviceInfo[]>([]);
  let available = $state(false);
  let pending = $state<Input | null>(null);
  let error = $state('');
  let generation = 0;

  async function refresh() {
    try { devices = await navigator.mediaDevices.enumerateDevices(); }
    catch { devices = []; }
  }

  export function open() {
    draft = $state.snapshot(settings);
    error = '';
    pending = null;
    available = window.isSecureContext && !!navigator.mediaDevices?.getUserMedia;
    if (available) {
      void refresh();
      navigator.mediaDevices.addEventListener('devicechange', refresh);
    }
    dialog.showModal();
  }

  export function isOpen() { return dialog?.open; }

  function close() {
    generation++;
    navigator.mediaDevices?.removeEventListener('devicechange', refresh);
  }

  async function configure(key: Input, enabled: boolean, deviceId = draft[key].deviceId) {
    const current = ++generation;
    draft[key] = { enabled, deviceId };
    error = '';
    pending = null;
    if (!enabled) return;
    pending = key;
    try {
      const stream = await navigator.mediaDevices.getUserMedia(
        key === 'camera' ? { video: device(deviceId) } : { audio: device(deviceId) }
      );
      stream.getTracks().forEach(track => track.stop());
      if (current === generation) await refresh();
    } catch {
      if (generation === current) {
        draft[key].enabled = false;
        error = key === 'camera' ? 'Camera unavailable. Check browser permissions.' : 'Microphone unavailable. Check browser permissions.';
      }
    } finally {
      if (generation === current) pending = null;
    }
  }

  function save() {
    if (!draft.name.trim() || pending) return;
    const value = { ...$state.snapshot(draft), name: draft.name.trim() };
    try { localStorage.setItem(storageKey, JSON.stringify(value)); }
    catch {
      error = 'Settings apply to this tab only. Browser storage is unavailable.';
      apply(value);
      return;
    }
    apply(value);
    dialog.close();
  }
</script>

<dialog bind:this={dialog} onclose={close} aria-labelledby="viewer-settings" closedby="any"
  class="m-auto w-[30rem] max-w-[calc(100vw-1.5rem)] rounded-3xl border border-white bg-white text-base-900 backdrop:bg-black/45 dark:border-base-850 dark:bg-base-900 dark:text-white dark:backdrop:bg-black/60">
  <header class="flex justify-between px-4 pt-3 pb-1">
    <h2 id="viewer-settings" class="self-center text-sm font-medium">Viewer settings</h2>
    <button type="button" class="cursor-pointer self-center rounded-lg py-1 text-base-500 transition hover:text-base-700 dark:text-base-400 dark:hover:text-base-200"
      aria-label="Close settings" onclick={() => dialog.close()}>
      <span aria-hidden="true" class="glyph size-4 mask-[url(iconoir/icons/xmark.svg)]"></span>
    </button>
  </header>
  <form onsubmit={e => { e.preventDefault(); save(); }} class="flex flex-col gap-2 px-4 pt-1 pb-4">
    <div>
      <label for="viewer-name" class="text-xs text-base-800 dark:text-base-200">Viewer name</label>
      <input id="viewer-name" required maxlength="64" bind:value={draft.name} placeholder="Kitchen" autocomplete="off"
        class="mt-1 block h-7 w-full rounded-lg border border-base-100/50 bg-base-50/40 px-2 text-xs text-base-700 outline-hidden transition-colors placeholder:text-base-300 focus:border-blue-400 dark:border-white/[.04] dark:bg-white/[.03] dark:text-base-300 dark:placeholder:text-base-700 dark:focus:border-blue-500" />
    </div>
    {#each inputs as input}
      {const options = $derived(devices.filter(d => d.kind === input.kind && d.deviceId && d.deviceId !== 'default'))}
      {const selected = $derived(draft[input.key].deviceId)}
      {const enabled = $derived(draft[input.key].enabled)}
      <div class="group flex min-h-7 items-center justify-between gap-2.5">
        <label for={input.key} class="shrink-0 text-xs text-base-800 transition-colors duration-150 group-hover:text-base-900 group-focus-within:text-base-900 dark:text-base-200 dark:group-hover:text-white dark:group-focus-within:text-white">
          {input.title}
        </label>
        <div class="relative ms-auto inline-flex w-fit min-w-0 max-w-full">
          <select aria-label={input.title + ' device'} value={selected} disabled={!available || !!pending}
            class="h-7 w-full max-w-full cursor-pointer appearance-none truncate rounded-lg border border-base-100/50 bg-base-50/40 ps-2.5 pe-8 text-start text-xs text-base-700 outline-hidden transition-colors [field-sizing:content] focus:border-blue-400 disabled:opacity-50 dark:border-white/[.04] dark:bg-white/[.03] dark:text-base-300 dark:focus:border-blue-500"
            onchange={e => configure(input.key, enabled, e.currentTarget.value)}>
            <option value="default">System default</option>
            {#each options as option, index}
              <option value={option.deviceId}>{option.label || input.title + ' ' + (index + 1)}</option>
            {/each}
            {#if selected && selected !== 'default' && !options.some(d => d.deviceId === selected)}
              <option value={selected}>Saved device (unavailable)</option>
            {/if}
          </select>
          <span aria-hidden="true" class="glyph pointer-events-none absolute end-2 top-1/2 -translate-y-1/2 text-base-400 mask-[url(iconoir/icons/nav-arrow-down.svg)] dark:text-base-500"></span>
        </div>
        <button type="button" id={input.key} role="switch" aria-label={input.title} aria-checked={enabled}
          disabled={(!available && !enabled) || (!!pending && pending !== input.key)}
          onclick={() => configure(input.key, !enabled)}
          class={['relative mx-[0.0625rem] h-4 w-7 shrink-0 cursor-pointer rounded-full transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50',
            enabled ? 'bg-base-900 dark:bg-white' : 'bg-base-300 dark:bg-base-700']}>
          <span class={['pointer-events-none absolute top-[0.125rem] block size-3 rounded-full bg-white transition-all duration-150',
            enabled ? 'start-[0.875rem] dark:bg-black' : 'start-[0.125rem] dark:bg-base-500']}></span>
        </button>
      </div>
    {/each}
    <p class="-mt-0.5 text-[0.6875rem] text-base-500 dark:text-base-400">
      {#if available}
        Enabling or switching an active device tests it briefly. After you save, agents with the API key can use enabled devices while this tab is visible.
      {:else}
        Use HTTPS or localhost in a supported browser to enable the camera and microphone.
      {/if}
    </p>
    <footer class="flex items-center justify-end gap-1.5 pt-1">
      {#if pending}<p role="status" class="me-auto text-xs text-base-500">Checking {pending} access…</p>{/if}
      {#if error}<p role="alert" class="me-auto text-xs text-red-600 dark:text-red-400">{error}</p>{/if}
      <button type="submit" class="flex h-7 shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-base-900 px-2.5 text-xs font-normal text-white transition hover:bg-black disabled:cursor-not-allowed disabled:opacity-60 dark:bg-base-100 dark:text-base-900 dark:hover:bg-white"
        disabled={!draft.name.trim() || !!pending}>Save</button>
    </footer>
  </form>
</dialog>

<style>
  dialog { font-variant-ligatures: no-contextual }
  @media (prefers-reduced-motion: no-preference) {
    dialog[open] { animation: reveal .2s cubic-bezier(.33, 1, .68, 1) }
    @keyframes reveal {
      from { transform: translateY(-8px) scale(.95); opacity: 0 }
    }
  }
</style>
