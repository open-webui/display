<script lang="ts">
  import { onMount, tick } from 'svelte';
  import { defaultSettings, device, storageKey, type Input, type Settings } from './media';

  import CapabilityProbe from './CapabilityProbe.svelte';
  import { controllable, permissionOptions, type Capabilities, type Discovery } from './capabilities';
  import type { Layer } from './application';

  let { settings, apply, overlays, stopOverlay, origin, discover, capabilities, theme }: {
    settings: Settings; apply: (value: Settings) => void;
    capabilities: Discovery; theme: string;
    discover: (context: keyof Discovery, value: Capabilities) => void;
    origin: string; overlays: Layer[]; stopOverlay: (token: string) => void;
  } = $props();
  const inputs = [
    { key: 'camera', title: 'Camera', kind: 'videoinput' },
    { key: 'microphone', title: 'Microphone', kind: 'audioinput' }
  ] as const;
  let dialog: HTMLDialogElement;
  let advanced: HTMLDetailsElement;
  let permissions = $state<HTMLDetailsElement>();
  let hasActions = $state(false);
  let saved = $state(false);
  let draft = $state(defaultSettings());
  let devices = $state<MediaDeviceInfo[]>([]);
  let available = $state(false);
  let pending = $state<Input | null>(null);
  let error = $state('');
  let generation = 0;
  let mounted = $state(false);
  onMount(() => { mounted = true; });
  let refreshCount = $state(0);
  const enabled = $derived(!!origin && settings.trusted);
  const current = $derived(enabled ? capabilities.trusted : capabilities.sandboxed);
  const controls = $derived(mounted && origin ? permissionOptions.filter(([key]) =>
    controllable(key) && current[key] !== 'unsupported'
  ) : []);
  const policy = (value: Settings) => JSON.stringify([
    value.trusted, value.access, value.camera.enabled, value.microphone.enabled
  ]);
  const policyKey = $derived(policy(settings));
  const policyChanged = $derived(policy(draft) !== policyKey);
  function refreshPermissions() { refreshCount++; }

  function receiveTrusted(value: Capabilities, actions: boolean) {
    hasActions = actions;
    discover('trusted', value);
  }

  async function refresh() {
    try { devices = await navigator.mediaDevices.enumerateDevices(); }
    catch { devices = []; }
  }

  export function open() {
    refreshPermissions();
    draft = $state.snapshot(settings);
    error = '';
    pending = null;
    available = window.isSecureContext && !!navigator.mediaDevices?.getUserMedia;
    if (available) {
      void refresh();
      navigator.mediaDevices.addEventListener('devicechange', refresh);
    }
    saved = false;
    for (const group of dialog.querySelectorAll('details')) group.open = false;
    dialog.showModal();
    dialog.scrollTop = 0;
  }

  export function dismiss() { dialog?.close(); }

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

  function toggleTrust() {
    draft.trusted = settings.trusted ? false : !draft.trusted;
    // Revoke immediately, without committing unrelated draft preferences.
    if (settings.trusted && !draft.trusted) apply({ ...$state.snapshot(settings), trusted: false });
  }

  async function save() {
    if (!draft.name.trim() || pending) return;
    const value = { ...$state.snapshot(draft), name: draft.name.trim() };
    try { localStorage.setItem(storageKey, JSON.stringify({ ...value, trusted: false })); }
    catch {
      error = 'Settings apply to this tab only. Browser storage is unavailable.';
      apply(value);
      return;
    }
    const authorize = value.trusted && policyChanged;
    if (authorize) hasActions = false;
    apply(value);
    if (authorize) {
      saved = true;
      advanced.open = true;
      await tick();
      if (permissions) {
        permissions.open = true;
        if (!permissions.hidden) permissions.scrollIntoView({block:'center'});
      }
    } else {
      dialog.close();
    }
  }
  $effect(() => {
    if (policyChanged || !enabled || draft.name !== settings.name ||
      draft.camera.deviceId !== settings.camera.deviceId || draft.microphone.deviceId !== settings.microphone.deviceId) saved = false;
    if (!origin && dialog?.open) draft.trusted = false;
  });
</script>

{#snippet toggle(key: string, title: string, enabled: boolean, disabled: boolean, change: () => void)}
        <button type="button" id={key} role="switch" aria-label={title} aria-checked={enabled}
          {disabled} onclick={change}
          class={['relative mx-[0.0625rem] h-4 w-7 shrink-0 cursor-pointer rounded-full transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50',
            enabled ? 'bg-base-900 dark:bg-white' : 'bg-base-300 dark:bg-base-700']}>
          <span class={['pointer-events-none absolute top-[0.125rem] block size-3 rounded-full bg-white transition-all duration-150',
            enabled ? 'start-[0.875rem] dark:bg-black' : 'start-[0.125rem] dark:bg-base-500']}></span>
        </button>
{/snippet}

{#snippet heading(title: string)}
  <summary class="flex min-h-7 cursor-pointer list-none items-center justify-between rounded-lg text-[0.8125rem] font-[450] text-base-900 dark:text-base-100 [&::-webkit-details-marker]:hidden">
    {title}
    <span aria-hidden="true" class="glyph text-base-500 transition-transform mask-[url(iconoir/icons/nav-arrow-down.svg)]"></span>
  </summary>
{/snippet}

<svelte:window onfocus={refreshPermissions} />
{#key policyKey}
  {#if mounted}<CapabilityProbe {settings} {theme} refresh={refreshCount} receive={value => discover('sandboxed', value)} />{/if}
{/key}
<dialog bind:this={dialog} onclose={close} aria-labelledby="viewer-settings" closedby="any"
  class="m-auto max-h-[calc(100dvh-1.5rem)] w-[30rem] max-w-[calc(100vw-1.5rem)] rounded-3xl bg-white text-base-900 shadow-xl backdrop:bg-black/45 dark:bg-base-900 dark:text-white dark:backdrop:bg-black/60">
  <header class="sticky top-0 z-10 flex justify-between bg-white px-5 pt-3 pb-1 dark:bg-base-900">
    <h2 id="viewer-settings" class="me-auto self-center text-sm font-medium">Viewer settings</h2>
    {#if enabled}
      <button type="button" class="me-2 flex h-6 cursor-pointer items-center gap-1.5 rounded-lg bg-black/[.035] px-2 text-xs text-base-700 hover:bg-base-100 dark:bg-white/[.06] dark:text-base-200 dark:hover:bg-base-800"
        onclick={toggleTrust} aria-label="Turn off Trusted mode" title="Turn off Trusted mode immediately">
        <span aria-hidden="true" class="size-1.5 rounded-full bg-amber-500"></span>
        Trusted
        <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/shield-minus.svg)]"></span>
      </button>
    {/if}
    <button type="button" class="-me-1.5 grid size-7 cursor-pointer place-items-center rounded-lg text-base-600 transition hover:bg-black/[.035] hover:text-base-900 dark:text-base-400 dark:hover:bg-white/[.045] dark:hover:text-white"
      aria-label="Close settings" onclick={() => dialog.close()}>
      <span aria-hidden="true" class="glyph size-4 mask-[url(iconoir/icons/xmark.svg)]"></span>
    </button>
  </header>
  <form oninput={() => saved = false} onsubmit={e => { e.preventDefault(); save(); }} class="flex flex-col gap-2 px-5 pt-2 pb-4">
    <div>
      <label for="viewer-name" class="text-xs text-base-800 dark:text-base-200">Viewer name</label>
      <input id="viewer-name" required maxlength="64" bind:value={draft.name} placeholder="Kitchen" autocomplete="off"
        class="mt-1 block h-7 w-full rounded-lg bg-black/[.035] px-2 text-xs text-base-700 outline-hidden transition-colors placeholder:text-base-300 focus-visible:ring-2 focus-visible:ring-base-300 dark:bg-white/[.045] dark:text-base-300 dark:placeholder:text-base-700 dark:focus-visible:ring-base-600" />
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
            class="h-7 w-full max-w-full cursor-pointer appearance-none truncate rounded-lg bg-black/[.035] ps-2.5 pe-8 text-start text-xs text-base-700 outline-hidden transition-colors [field-sizing:content] focus-visible:ring-2 focus-visible:ring-base-300 disabled:opacity-50 dark:bg-white/[.045] dark:text-base-300 dark:focus-visible:ring-base-600"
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
        {@render toggle(input.key, input.title, enabled, (!available && !enabled) || (!!pending && pending !== input.key),
          () => configure(input.key, !enabled))}
      </div>
    {/each}
    {#if !available}
      <p class="text-[0.6875rem] text-base-600 dark:text-base-400">Use HTTPS or localhost to enable the camera and microphone.</p>
    {:else if draft.camera.enabled || draft.microphone.enabled}
      <p class="text-[0.6875rem] text-base-600 dark:text-base-400">Agents with the key can capture while this tab is visible.</p>
    {/if}

    <details bind:this={advanced} hidden={!origin && !overlays.length} class="mt-3">
      {@render heading('Advanced')}
      <div class="mt-2 flex flex-col gap-2">
        {#if origin}
          <div class="flex min-h-7 items-center justify-between text-xs text-base-800 dark:text-base-200">
            <label for="trusted">Trusted mode</label>
            {@render toggle('trusted', 'Trusted mode', draft.trusted, false, toggleTrust)}
          </div>
          <p class="-mt-0.5 text-[0.6875rem] text-base-600 dark:text-base-400">
            Apps on <strong class="break-all font-medium">{origin}</strong> can request device access. Only enable this for agents you trust.
            Hiding or reloading this tab ends the session.
          </p>
          <details bind:this={permissions} hidden={!controls.length && !(enabled && hasActions)}>
            {@render heading('Permissions')}
            {#each controls as [key, label]}
              <div class="mt-2 flex min-h-7 items-center justify-between gap-2.5 text-xs text-base-800 dark:text-base-200">
                <label for={key}>{label}</label>
                {@render toggle(key, label, draft.access[key] === true, false, () => draft.access[key] = !draft.access[key])}
              </div>
            {/each}
            {#if enabled}
              <!-- Keep discovery running when there are no actions or the section is collapsed. -->
              <div class="mt-2" hidden={policyChanged || !hasActions}>
                {#key policyKey}
                  <CapabilityProbe {origin} {settings} {theme} refresh={refreshCount} receive={receiveTrusted} />
                {/key}
              </div>
            {/if}
            {#if draft.trusted && policyChanged}
              <p class="mt-2 text-[0.6875rem] text-base-600 dark:text-base-400">Save to apply changes and authorize devices here.</p>
            {:else if controls.length}
              <p class="mt-2 text-[0.6875rem] text-base-600 dark:text-base-400">Trusted apps can request enabled permissions. The browser may ask for approval.</p>
            {/if}
          </details>
        {/if}
        {#if overlays.length}
          <details>
            {@render heading('Active overlays')}
            {#each overlays as layer (layer.token)}
              <div class="mt-2 flex min-h-7 items-center justify-between gap-2 text-xs text-base-800 dark:text-base-200">
                <span class="truncate">{layer.id || 'Unnamed overlay'}</span>
                <button type="button" class="h-7 cursor-pointer rounded-lg bg-black/[.035] px-2.5 text-base-800 transition-colors hover:bg-base-100 dark:bg-white/[.06] dark:text-base-100 dark:hover:bg-base-800"
                  onclick={() => stopOverlay(layer.token)}>Stop</button>
              </div>
            {/each}
          </details>
        {/if}
      </div>
    </details>
    <footer class="sticky bottom-0 flex items-center justify-end gap-1.5 bg-white py-1 dark:bg-base-900">
      {#if saved}<p role="status" class="sr-only">Saved</p>{/if}
      {#if pending}<p role="status" class="me-auto text-xs text-base-500">Checking {pending} access…</p>{/if}
      {#if error}<p role="alert" class="me-auto text-xs text-base-700 dark:text-base-300">{error}</p>{/if}
      <button type="submit" class="flex h-7 shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-base-900 px-2.5 text-xs font-normal text-white transition hover:bg-black disabled:cursor-not-allowed disabled:opacity-60 dark:bg-base-100 dark:text-base-900 dark:hover:bg-white"
        disabled={!draft.name.trim() || !!pending}>{saved ? 'Done' : 'Save'}</button>
    </footer>
  </form>
</dialog>

<style>
  details[open] > summary > .glyph { transform: rotate(180deg) }
  dialog { font-variant-ligatures: no-contextual }
  @media (prefers-reduced-motion: no-preference) {
    dialog[open] { animation: reveal .2s cubic-bezier(.33, 1, .68, 1) }
    @keyframes reveal {
      from { transform: translateY(-8px) scale(.95); opacity: 0 }
    }
  }
</style>
