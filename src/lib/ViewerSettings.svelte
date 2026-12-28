<script lang="ts">
  import { onMount, tick } from 'svelte';
  import { defaultSettings, device, storageKey, type Input, type Settings } from './media';

  import CapabilityProbe from './CapabilityProbe.svelte';
  import FullscreenButton from './FullscreenButton.svelte';
  import { controllable, permissionOptions, type Capabilities, type Discovery } from './capabilities';
  import type { Layer } from './application';

  let { assigned, renameViewer, settings, apply, overlays, stopOverlay, origin, discover, capabilities, theme }: {
    renameViewer: (name: string) => Promise<void>;
    assigned: string; settings: Settings; apply: (value: Settings) => void;
    capabilities: Discovery; theme: string;
    discover: (context: keyof Discovery, value: Capabilities) => void;
    origin: string; overlays: Layer[]; stopOverlay: (token: string) => void;
  } = $props();
  const inputs = [
    { key: 'camera', title: 'Camera', kind: 'videoinput', description: 'Let agents take photos and record video.' },
    { key: 'microphone', title: 'Microphone', kind: 'audioinput', description: 'Let agents record audio, including sound for videos.' }
  ] as const;
  let dialog: HTMLDialogElement;
  let advanced: HTMLDetailsElement;
  let permissions = $state<HTMLDetailsElement>();
  let hasActions = $state(false);
  let saved = $state(false);
  let nameInput = $state<HTMLInputElement>();
  let editedName = $state<string>();
  let renaming = $state(false);
  const viewerName = $derived(editedName ?? (assigned || settings.name));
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
    editedName = undefined;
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
    const name = viewerName.trim();
    if (!name || pending || renaming) return;
    if (assigned && name !== assigned) {
      const current = generation;
      renaming = true;
      try {
        await renameViewer(name);
      } catch (e) {
        if (current === generation) {
          error = e instanceof Error ? e.message : 'Could not rename this viewer.';
          nameInput?.select();
        }
        return;
      } finally {
        renaming = false;
      }
      if (current !== generation || !dialog.open) return;
    }
    editedName = undefined;
    const value = $state.snapshot(draft);
    if (!assigned) value.name = name;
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
    if (policyChanged || !enabled || editedName !== undefined ||
      draft.camera.deviceId !== settings.camera.deviceId || draft.microphone.deviceId !== settings.microphone.deviceId) saved = false;
    if (!origin && dialog?.open) draft.trusted = false;
  });
</script>

{#snippet toggle(key: string, title: string, enabled: boolean, disabled: boolean, change: () => void, descriptionId?: string)}
        <button type="button" id={key} role="switch" aria-label={title} aria-checked={enabled} aria-describedby={descriptionId}
          {disabled} onclick={change}
          class={['relative mx-[0.0625rem] h-4 w-7 shrink-0 cursor-pointer rounded-full transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50',
            enabled ? 'bg-base-900 dark:bg-white' : 'bg-base-300 dark:bg-base-700']}>
          <span class={['pointer-events-none absolute top-[0.125rem] block size-3 rounded-full bg-white transition-all duration-150',
            enabled ? 'start-[0.875rem] dark:bg-black' : 'start-[0.125rem] dark:bg-base-500']}></span>
        </button>
{/snippet}

{#snippet heading(title: string, description?: string)}
  {const hintId = $derived(description ? title.replaceAll(' ', '-') + '-hint' : undefined)}
  <summary class="cursor-pointer list-none [&::-webkit-details-marker]:hidden" aria-label={title} aria-describedby={hintId}>
    <span class="setting-row">
      <span>{title}</span>
      <span aria-hidden="true" class="glyph me-1.5 text-base-500 transition-transform mask-[url(iconoir/icons/nav-arrow-down.svg)]"></span>
    </span>
    {#if description}<span id={hintId} class="hint -mt-0.5">{description}</span>{/if}
  </summary>
{/snippet}

<svelte:window onfocus={refreshPermissions} />
{#key policyKey}
  {#if mounted}<CapabilityProbe {settings} {theme} refresh={refreshCount} receive={value => discover('sandboxed', value)} />{/if}
{/key}
<dialog bind:this={dialog} onclose={close} aria-label="Viewer settings" closedby="any"
  class="m-auto max-h-[calc(100dvh-1.5rem)] w-96 max-w-[calc(100vw-1.5rem)] rounded-3xl bg-white text-base-900 shadow-xl backdrop:bg-black/45 dark:bg-base-900 dark:text-white dark:backdrop:bg-black/60">
  <header class="sticky top-0 z-10 flex items-center gap-1.5 bg-white px-4 pt-3 pb-1.5 dark:bg-base-900">
    <h2 class="me-auto text-[15px] font-medium text-base-900 dark:text-base-100">Settings</h2>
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
  <form oninput={() => saved = false} onsubmit={e => { e.preventDefault(); save(); }} class="flex flex-col gap-1 px-4 pb-3">
    <label class="setting-row grid grid-cols-[6rem_minmax(0,1fr)]">
      <span>Viewer name</span>
      <input id="viewer-name" type="text" bind:this={nameInput} value={viewerName} aria-describedby="viewer-name-hint"
        class="h-8 w-full min-w-0 truncate rounded-lg bg-black/[.035] px-2.5 text-start text-base-900 outline-hidden transition-colors placeholder:text-base-500 focus:bg-black/[.06] dark:bg-white/[.055] dark:text-base-100 dark:focus:bg-white/[.09]"
        required maxlength="64" autocomplete="off" placeholder="Viewer name" readonly={renaming}
        onfocus={e => e.currentTarget.select()}
        oninput={e => { editedName = e.currentTarget.value; error = ''; }}
        onkeydown={e => {
          if (e.key !== 'Escape' || e.isComposing || renaming || editedName === undefined) return;
          e.preventDefault();
          editedName = undefined;
          error = '';
          e.currentTarget.blur();
        }} />
    </label>
    <p id="viewer-name-hint" class="hint -mt-1.5">Agents use this name to find your viewer.</p>
    {#each inputs as input}
      {const options = $derived(devices.filter(d => d.kind === input.kind && d.deviceId && d.deviceId !== 'default'))}
      {const selected = $derived(draft[input.key].deviceId)}
      {const enabled = $derived(draft[input.key].enabled)}
      <div class="setting-row">
        <label for={input.key} class="shrink-0">{input.title}</label>
        {#if available && enabled}
          <div class="relative ms-auto inline-flex w-fit min-w-0 max-w-full">
            <select aria-label={input.title + ' device'} value={selected} disabled={!available || !!pending}
              class="h-7 w-full max-w-full cursor-pointer appearance-none truncate rounded-lg bg-transparent ps-2 pe-6 text-end text-xs text-base-600 outline-hidden transition-colors [field-sizing:content] hover:text-base-900 focus-visible:ring-1 focus-visible:ring-base-300 disabled:opacity-50 dark:text-base-400 dark:hover:text-white dark:focus-visible:ring-base-600 dark:scheme-dark"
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
        {/if}
        {@render toggle(input.key, input.title, enabled, (!available && !enabled) || (!!pending && pending !== input.key),
          () => configure(input.key, !enabled), input.key + '-hint')}
      </div>
      <p id={input.key + '-hint'} class="hint -mt-1.5">{input.description}</p>
    {/each}
    {#if !available}
      <p class="text-[0.6875rem] text-base-600 dark:text-base-400">Use HTTPS or localhost to enable the camera and microphone.</p>
    {:else if draft.camera.enabled || draft.microphone.enabled}
      <p class="text-[0.6875rem] text-base-600 dark:text-base-400">Assigned agents can capture while this tab is visible.</p>
    {/if}

    <FullscreenButton labeled />
    <details bind:this={advanced} hidden={!origin && !overlays.length}>
      {@render heading('Advanced')}
      <div class="mt-1 flex flex-col gap-1.5 ps-3">
        {#if origin}
          <div class="setting-row">
            <label for="trusted">Trusted mode</label>
            {@render toggle('trusted', 'Trusted mode', draft.trusted, false, toggleTrust, 'trusted-hint')}
          </div>
          <p id="trusted-hint" class="hint -mt-1.5">
            Assigned agents can run apps with device access on <strong class="font-medium [overflow-wrap:anywhere]">{origin}</strong>. Trust ends when you hide or reload this tab.
          </p>
          <details bind:this={permissions} hidden={!controls.length && !(enabled && hasActions)}>
            {@render heading('Permissions', 'Choose which devices and features trusted apps can request.')}
            {#each controls as [key, label]}
              <div class="setting-row mt-1">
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
            {/if}
          </details>
        {/if}
        {#if overlays.length}
          <details>
            {@render heading('Active overlays', 'Stop an overlay without clearing the screen.')}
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
    <footer class="sticky bottom-0 flex items-center justify-end gap-1.5 bg-white pt-1.5 dark:bg-base-900">
      {#if saved}<p role="status" class="sr-only">Saved</p>{/if}
      {#if pending}<p role="status" class="me-auto text-xs text-base-500">Checking {pending} access…</p>{/if}
      {#if error}<p role="alert" class="me-auto text-xs text-base-700 dark:text-base-300">{error}</p>{/if}
      <button type="submit" class="flex h-7 shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-base-900 px-2.5 text-xs font-normal text-white transition hover:bg-black disabled:cursor-not-allowed disabled:opacity-60 dark:bg-base-100 dark:text-base-900 dark:hover:bg-white"
        disabled={!viewerName.trim() || !!pending || renaming}>{saved ? 'Done' : 'Save'}</button>
    </footer>
  </form>
</dialog>

<style>
  .setting-row { min-height: 2.25rem; font-size: 0.8125rem; line-height: 1.25rem }
  .hint { display: block; font-size: 0.6875rem; line-height: 1rem; color: var(--color-base-600) }
  :global(.dark) .hint { color: var(--color-base-400) }
  details[open] > summary .glyph { transform: rotate(180deg) }
  dialog { font-variant-ligatures: no-contextual }
  @media (prefers-reduced-motion: no-preference) {
    dialog[open] { animation: reveal .2s cubic-bezier(.33, 1, .68, 1) }
    @keyframes reveal {
      from { transform: translateY(-8px) scale(.95); opacity: 0 }
    }
  }
</style>
