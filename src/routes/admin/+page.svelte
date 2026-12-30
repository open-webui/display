<script lang="ts">
  import { EventSource } from 'eventsource';
  import { onMount, tick } from 'svelte';
  import { MediaQuery } from 'svelte/reactivity';
  import Store from './Store.svelte';
  import AccessPanel, { type Access } from './Access.svelte';
  import Editor from './Editor.svelte';
  import SignIn from './SignIn.svelte';
  import logo from '$lib/open-webui.png';
  import Preview from './Preview.svelte';
  import Section from './Section.svelte';

  type Screen = { id: number; title: string | null; created_at: string; live: boolean; inherited?: boolean; device: string };
  type Device = { id: string; name: string; online: boolean; screen?: boolean };
  type Library = { id: string; name: string; online: boolean; screen?: boolean; screens: Screen[]; stores?: Record<string, { id: string; access: string }> };
  const pageSize = 10;
  let devices = $state<Device[]>([]);
  let device = $state('');
  let access = $state.raw<Access>({required: true, paired: [], pending: [], keys: [], stores: []});
  let page = $state<'Devices' | 'API Keys' | 'Stores' | ''>('');

  let storeId = $state('');
  const store = $derived(page === 'Stores' ? access.stores.find(s => s.id === storeId) : undefined);
  // Match the authors recorded on stores. Up to 0.6, devices were saved as viewers.
  const authors = $derived(new Map([
    ...access.keys.map(k => ['key:' + k.id, k.name] as const), ...devices.flatMap(v => ['device:', 'viewer:'].map(type => [type + v.id, v.name] as const))
  ]));

  function changePage(value: typeof page) {
    page = value;
    storeId = '';
    filtering = false;
    query = '';
    drawer = false;
  }
  let overrides = $state(false);
  let liveState = $state('{}');
  let liveStores = $state.raw<Record<string, { id: string; rev: string }>>({});
  const scopeOf = (id: string) => id ? '?device=' + id : '';
  const scope = $derived(scopeOf(device));
  const active = $derived(devices.find(v => v.id === device));
  const available = $derived(!device || !!active);

  function displayName(item: Device) {
    const duplicate = devices.some(v => v.id !== item.id && v.name.toLowerCase() === item.name.toLowerCase());
    return item.name + (duplicate || item.name.toLowerCase() === 'broadcast' ? ' · ' + item.id.slice(0, 6) : '');
  }

  function label(item: Device) {
    return displayName(item) + (item.online || item.screen === false ? '' : ' · Offline');
  }

  function isLive(item: Screen) {
    return item.live && (!!item.device || !overrides);
  }

  function showLabel(item: Screen) {
    return item.live ? 'Show on all devices' : 'Show';
  }

  const date = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' });
  const time = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });
  let key = $state('');
  let libraries = $state.raw<Library[] | null>(null);
  let limits = $state<Record<string, number>>({});
  let selected = $state<number>();
  let filtering = $state(false);
  let screenSearch = $state<HTMLInputElement>();
  function newScreen(id = device) {
    changePage('');
    loadLibrary(id);
    editing = {};
  }
  function toggleSidebar() {
    if (desktop.current) {
      collapsed = !collapsed;
      try { localStorage.setItem('portal.sidebarCollapsed', String(collapsed)); } catch {}
    } else drawer = !drawer;
  }
  async function focusSearch() {
    filtering = true;
    await tick();
    screenSearch?.focus();
  }
  function closeSearch() {
    filtering = false;
    query = '';
  }
  let query = $state('');
  let loading = $state(false);
  let publishing = $state(false);
  let menu = $state<HTMLDivElement>()!;
  let confirmDelete = $state<HTMLDialogElement>()!;
  let editing = $state<Partial<Screen>>();
  let renaming = $state<string>();
  let title = $state('');
  let titleInput = $state<HTMLInputElement>();
  let target = $state<Screen>();
  let confirmShare = $state<HTMLDialogElement>()!;
  // A screen on its way to another library. Keeps the copy's ID, so a retry never saves it twice.
  let sharing = $state<{ screen: Screen; to: { id: string; name: string }; content: string; duration: number | null; saved?: number; error?: string }>();
  let dragging = $state<Screen>();
  let trigger: HTMLButtonElement;
  let deleting = $state(false);
  let error = $state('');
  let ready = $state(false);
  let duration = $state<number | null>(null);
  const desktop = new MediaQuery('(min-width: 48rem)');
  const minWidth = 220;
  const maxWidth = 480;
  let sidebarWidth = $state(245);
  let drag: { pointer: number; x: number; width: number } | undefined;
  let collapsed = $state(false);
  let drawer = $state(false);
  const showPicker = $derived(devices.length > 0 || !!device);
  const sidebarOpen = $derived(desktop.current ? !collapsed : drawer);
  let list = $state<HTMLDivElement>();
  let strip = $state<HTMLElement>();

  const name = (screen: Screen) => screen.title || 'Untitled screen';
  const rowKey = (screen: Screen) => screen.device + ':' + screen.id;
  const search = $derived(query.trim().toLowerCase());
  const matches = (screen: Screen) => name(screen).toLowerCase().includes(search);
  const results = $derived(libraries?.find(l => l.id === device)?.screens ?? []);
  const sections = $derived((libraries ?? []).map(library => {
    const found = library.screens.filter(matches);
    const limit = search ? found.length : limits[library.id] ?? pageSize;
    // Whatever is on display stays listed, however old it is.
    const rows = found.filter((s, i) => i < limit || s.live);
    return { ...library, rows, more: found.length - rows.length };
  }).filter(library => library.screen !== false && (!search || library.rows.length || (dragging && library.id !== dragging.device))));
  const screen = $derived(results.find(s => s.id === selected) ?? results[0]);
  const index = $derived(results.indexOf(screen));

  const posted = $derived(screen && new Date(screen.created_at));

  $effect(() => {
    if (desktop.current) drawer = false;
  });

  $effect(() => {
    strip?.children[index]?.scrollIntoView({ inline: 'center', block: 'nearest' });
  });

  function shortDate(created: string) {
    const d = new Date(created);
    return d.toDateString() === new Date().toDateString() ? time.format(d) : date.format(d);
  }

  let stream: EventSource | undefined;

  function selectDevice(id: string) {
    changePage('');
    loadLibrary(id);
  }

  function selectScreen(item: Screen) {
    page = '';
    drawer = false;
    loadLibrary(item.device);
    selected = item.id;
  }

  function showMore(id: string) {
    limits[id] = (limits[id] ?? pageSize) + pageSize;
  }

  function loadLibrary(id: string) {
    if (id === device) return;
    stream?.close();
    loading = false;
    device = id;
    liveState = '{}';
    liveStores = {};
    selected = undefined;
    target = undefined;
    renaming = undefined;
    ready = false;
    drawer = false;
    signIn();
  }

  function signIn() {
    if (loading) return;
    loading = true;
    error = '';
    const source = new EventSource('/portal/history/events?admin=true' + (device ? '&device=' + device : ''), {
      fetch: (url, init) => fetch(url, {
        ...init, redirect: 'error', headers: { ...init.headers, 'X-API-Key': key }
      })
    });
    stream = source;
    source.onmessage = event => {
      if (stream !== source) return;
      const snapshot = JSON.parse(event.data);
      devices = snapshot.devices;
      access = snapshot.access;
      overrides = snapshot.overrides;
      liveState = JSON.stringify(snapshot.state ?? {});
      liveStores = snapshot.stores;
      const own = (id: string, items: Screen[]) => items.map(s => ({ ...s, device: id }));
      const shared = own('', snapshot.screens);
      const broadcast = shared.find(s => s.live);
      const loaded: Library[] = [{ id: '', name: 'Broadcast', online: false, screens: shared },
        ...snapshot.devices.map((v: Library & { inherit: boolean }) => ({
          ...v, screens: [...(v.inherit && broadcast ? [{ ...broadcast, device: v.id, inherited: true }] : []), ...own(v.id, v.screens)]
        }))];
      const entries = loaded.find(l => l.id === device)?.screens ?? [];
      if (!entries.some(s => s.id === selected)) selected = entries.find(s => s.live)?.id ?? entries[0]?.id;
      if (target) {
        const previous = rowKey(target);
        target = loaded.flatMap(l => l.screens).find(s => rowKey(s) === previous);
        if (!target) {
          menu.hidePopover();
          confirmDelete.close();
        }
      }
      libraries = loaded;
      loading = false;
      error = '';
      if (access.required && !available) {
        editing = undefined;
        loadLibrary('');
      }
    };
    source.onerror = event => {
      if (stream !== source) return;
      if (event.code === 404 && device) {
        loading = false;
        editing = undefined;
        return loadLibrary('');
      }
      if (event.code === 401 || event.code === 403 || !libraries || stream?.readyState === EventSource.CLOSED) {
        stream?.close();
        libraries = null;
        loading = false;
        device = '';
        key = '';
        error = event.code === 401 ? 'Invalid API key' :
          event.code === 403 ? 'Enter the admin API key.' : 'Could not load saved screens';
      } else {
        error = 'Reconnecting…';
      }
    };
  }

  function openMenu(button: HTMLButtonElement, item: Screen) {
    if (button === trigger && menu.matches(':popover-open')) {
      menu.hidePopover();
      return;
    }
    target = item;
    trigger = button;
    const rect = button.getBoundingClientRect();
    menu.showPopover();
    void tick().then(() => {
      menu.style.left = Math.max(6, rect.right - menu.offsetWidth) + 'px';
      const below = rect.bottom + menu.offsetHeight + 4 < innerHeight;
      menu.style.top = (below ? rect.bottom + 3 : rect.top - menu.offsetHeight - 3) + 'px';
      menu.querySelector<HTMLButtonElement>('button:enabled')?.focus();
    });
  }

  async function startRename(item: Screen) {
    menu.hidePopover();
    renaming = rowKey(item);
    title = item.title ?? '';
    await tick();
    titleInput?.select();
  }

  async function rename(item: Screen) {
    if (renaming !== rowKey(item)) return;
    renaming = undefined;
    const value = title.trim();
    if (!value || value === item.title) return;
    try {
      const response = await fetch('/portal/history/' + item.id + scopeOf(item.device), {
        method: 'PATCH', headers: { 'Content-Type': 'application/json', 'X-API-Key': key },
        body: JSON.stringify({ title: value })
      });
      if (!response.ok) throw Error();
      if (!value.toLowerCase().includes(search)) query = '';
    } catch {
      error = 'Could not rename this screen.';
    }
  }

  function saved(id: number) {
    editing = undefined;
    selected = id;
    query = '';
    drawer = false;
    list?.scrollTo(0, 0);
  }

  async function remove() {
    if (!target || deleting) return;
    deleting = true;
    try {
      const response = await fetch('/portal/history/' + target.id + scopeOf(target.device), {
        method: 'DELETE', headers: { 'X-API-Key': key }
      });
      if (!response.ok) throw Error();
      confirmDelete.close();
      deleting = false;
    } catch {
      deleting = false;
      confirmDelete.close();
      error = 'Could not delete this screen.';
    }
  }

  async function show(item: Screen) {
    if (publishing || isLive(item)) return;
    menu.hidePopover();
    publishing = true;
    try {
      const response = await fetch('/portal/history/' + item.id + scopeOf(item.device), {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-API-Key': key },
        // The server detaches stores unless they are named again.
        body: JSON.stringify({ stores: libraries?.find(l => l.id === item.device)?.stores ?? {} })
      });
      if (!response.ok) throw Error();
      publishing = false;
      selectScreen(item);
    } catch {
      error = 'Could not show this screen. Try again.';
      publishing = false;
    }
  }

  async function share(item: Screen, to = { id: '', name: 'Broadcast' }) {
    menu.hidePopover();
    if (publishing) return;
    publishing = true;
    try {
      const response = await fetch('/portal/history/' + item.id + scopeOf(item.device), { headers: { 'X-API-Key': key } });
      if (!response.ok) throw Error();
      const { content, duration } = await response.json();
      sharing = { screen: item, to, content, duration };
      confirmShare.showModal();
    } catch {
      error = 'Could not load this screen. Try again.';
    }
    publishing = false;
  }

  async function saveShared(publish: boolean) {
    if (!sharing || publishing) return;
    publishing = true;
    sharing.error = undefined;
    const { to } = sharing;
    const headers = { 'Content-Type': 'application/json', 'X-API-Key': key };
    try {
      if (!sharing.saved) {
        const response = await fetch('/portal/history' + scopeOf(to.id), {
          method: 'POST', headers,
          body: JSON.stringify({ content: sharing.content, title: sharing.screen.title, duration: sharing.duration })
        });
        if (!response.ok) throw Error(response.status === 409 ? `No room in ${to.name} for another screen.` : `Could not save to ${to.name}. Try again.`);
        sharing.saved = (await response.json()).id as number;
      }
      if (publish) {
        const response = await fetch('/portal/history/' + sharing.saved + scopeOf(to.id), { method: 'POST', headers });
        if (!response.ok) throw Error(`Saved to ${to.name}, but could not show it. Try again.`);
      }
      const id = sharing.saved;
      confirmShare.close();
      query = '';
      changePage('');
      loadLibrary(to.id);
      selected = id;
    } catch (cause) {
      sharing.error = cause instanceof Error && !(cause instanceof TypeError) ? cause.message :
        sharing.saved ? `Saved to ${to.name}, but could not show it. Try again.` : `Could not save to ${to.name}. Try again.`;
    }
    publishing = false;
  }

  async function move(offset: number) {
    const items = search ? results.filter(matches) : results;
    const next = items.indexOf(screen) + offset;
    if (!items[next]) return;
    selected = items[next].id;
    if (!search && next >= (limits[device] ?? pageSize)) showMore(device);
    await tick();
    const row = list?.querySelector<HTMLButtonElement>('[aria-current="true"]');
    if (list?.contains(document.activeElement)) row?.focus({ preventScroll: true });
    row?.scrollIntoView({ block: 'nearest' });
  }

  function resizeSidebar(delta: number, start = sidebarWidth) {
    const width = start + (document.documentElement.dir === 'rtl' ? -delta : delta);
    sidebarWidth = Math.max(minWidth, Math.min(maxWidth, width));
  }

  function saveWidth() {
    try { localStorage.setItem('sidebarWidth', String(sidebarWidth)); } catch {}
  }

  function navigate(event: KeyboardEvent) {
    if (event.key === 'Escape' && filtering && event.target === screenSearch) {
      event.preventDefault();
      closeSearch();
      return;
    }
    if (page && event.key === 'Escape') drawer = false;
    if (page || event.target instanceof HTMLSelectElement || confirmDelete?.open || confirmShare?.open || editing || renaming) return;
    if (menu?.matches(':popover-open')) {
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        const buttons = Array.from(menu.querySelectorAll<HTMLButtonElement>('button:enabled'));
        const i = buttons.findIndex(b => b === document.activeElement);
        buttons[(i + (event.key === 'ArrowDown' ? 1 : -1) + buttons.length) % buttons.length]?.focus();
      }
      return;
    }
    const typing = event.target instanceof HTMLInputElement;
    if (event.key === 'Escape' && (!typing || !query)) drawer = false;
    if (!screen || event.altKey || event.metaKey || event.ctrlKey || event.isComposing) return;
    if (typing && event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return;
    if (['ArrowLeft', 'ArrowUp', 'ArrowRight', 'ArrowDown'].includes(event.key)) {
      event.preventDefault();
      void move(event.key === 'ArrowLeft' || event.key === 'ArrowUp' ? -1 : 1);
    }
  }

  onMount(() => {
    try {
      collapsed = localStorage.getItem('portal.sidebarCollapsed') === 'true';
      const width = Number(localStorage.getItem('sidebarWidth'));
      if (width >= minWidth && width <= maxWidth) sidebarWidth = width;
    } catch {}
    return () => stream?.close();
  });
</script>

{#snippet onDisplay()}
  <span class="glyph size-3 text-base-500 mask-[url(iconoir/icons/chromecast.svg)]" title="On display">
    <span class="sr-only">On display</span>
  </span>
{/snippet}

{#snippet devicePicker()}
  <label class="relative flex h-7 min-w-0 items-center gap-1 rounded-lg px-1.5 transition-colors hover:bg-black/[.04] focus-within:bg-black/[.04] dark:hover:bg-white/[.06] dark:focus-within:bg-white/[.06]">
    <span class="truncate">{active ? label(active) : device ? 'Device offline' : 'Broadcast'}</span>
    <span aria-hidden="true" class="glyph size-3 shrink-0 mask-[url(iconoir/icons/nav-arrow-down.svg)]"></span>
    <select aria-label="Device" value={device} disabled={loading || publishing || deleting || !!editing}
      class="absolute inset-0 w-full cursor-pointer opacity-0" onchange={e => selectDevice(e.currentTarget.value)}>
      <option value="">Broadcast</option>
      {#each devices as item (item.id)}
        <option value={item.id}>{label(item)}</option>
      {/each}
      {#if !available}<option value={device} disabled>Device offline</option>{/if}
    </select>
  </label>
{/snippet}

<svelte:head><title>Portal · Admin</title></svelte:head>
<svelte:window onkeydown={navigate} />

{#if !libraries}
  <SignIn bind:key {loading} {error} {signIn} />
{:else}
  <div class="admin flex h-dvh bg-white text-[13px] leading-5 text-base-700 dark:bg-base-900 dark:text-base-300">
    {#if drawer}
      <button class="fixed inset-0 z-10 bg-black/40 md:hidden" aria-label="Dismiss sidebar" onclick={() => drawer = false}></button>
    {/if}
    <aside style:--sidebar-width={sidebarWidth + 'px'}
      class={['fixed inset-y-0 left-0 z-20 w-[min(380px,100vw-40px)] shrink-0 flex-col bg-base-50 dark:bg-base-950 md:relative md:w-(--sidebar-width)',
      drawer ? 'flex shadow-xl' : 'hidden', !collapsed && 'md:flex']}>
      <div class="flex h-[38px] shrink-0 items-center gap-1 px-1 md:px-1.5">
        <a class="me-auto grid size-8.5 place-items-center rounded-xl hover:bg-base-100 dark:hover:bg-base-900"
          href="/" target="_blank" rel="noopener" aria-label="Open Portal" title="Open Portal">
          <img src={logo} class="size-5 rounded-full dark:invert" alt="" />
        </a>
        <button class="icon tip below end size-7.5" aria-label="Close sidebar" onclick={toggleSidebar}>
          <span class="glyph size-4 mask-[url(iconoir/icons/sidebar-collapse.svg)]"></span>
        </button>
      </div>
      <div class="flex min-h-0 flex-1 flex-col px-1 pb-1 md:px-1.5">
        <nav class="flex flex-col gap-px px-1 pt-1 md:p-0" aria-label="Admin navigation">
          {#if filtering}
            <div class="nav-item pe-1!">
              <span class="glyph mask-[url(iconoir/icons/search.svg)]"></span>
              <input type="search" bind:this={screenSearch} placeholder="Search screens" aria-label="Search saved screens"
                bind:value={query} oninput={() => page = ''}
                class="min-w-0 flex-1 bg-transparent text-base-900 outline-hidden placeholder:text-base-500 dark:text-white" />
              <button class="icon" aria-label="Close search" onclick={closeSearch}>
                <span class="glyph mask-[url(iconoir/icons/xmark.svg)]"></span>
              </button>
            </div>
          {:else}
            <button class="nav-item" onclick={focusSearch}>
              <span class="glyph mask-[url(iconoir/icons/search.svg)]"></span>Search
            </button>
          {/if}
          <button class="nav-item" aria-current={page === 'Devices' ? 'page' : undefined}
            aria-label="Devices" onclick={() => changePage('Devices')}>
            <span class="glyph mask-[url(iconoir/icons/multi-window.svg)]"></span>Devices
            {#if access.pending.length}
              <span class="ms-auto min-w-4 rounded-full bg-black/[.06] px-1 text-center text-[10px] leading-4 text-base-700 dark:bg-white/[.08] dark:text-base-300">
                {access.pending.length}
              </span>
            {/if}
          </button>
          <button class="nav-item" aria-current={page === 'API Keys' ? 'page' : undefined} onclick={() => changePage('API Keys')}>
            <span class="glyph mask-[url(iconoir/icons/key.svg)]"></span>API Keys
          </button>
          <button class="nav-item" aria-current={page === 'Stores' ? 'page' : undefined} onclick={() => changePage('Stores')}>
            <span class="glyph mask-[url(iconoir/icons/database.svg)]"></span>Stores
          </button>
        </nav>
        <div class="min-h-0 flex-1 overflow-y-auto pt-4 [scrollbar-width:none]" bind:this={list}>
          {#each sections as library (library.id)}
            {const heading = $derived(library.id ? displayName(library) : library.name)}
            <Section id={library.id || 'broadcast'} name={heading} online={library.online} forceOpen={!!search}
              addLabel={'New screen for ' + heading} add={() => newScreen(library.id)}
              drop={dragging && library.id !== dragging.device ? () => {
                const item = dragging;
                dragging = undefined;
                if (item) void share(item, { id: library.id, name: heading });
              } : undefined}>
              {#each library.rows as item (rowKey(item))}
                {#if renaming === rowKey(item)}
                  <input bind:this={titleInput} bind:value={title} aria-label="Rename screen" maxlength="120"
                    class="h-8 w-full rounded-xl bg-black/[.035] px-[11px] outline-none md:px-2 dark:bg-white/[.045]"
                    onblur={() => rename(item)} onkeydown={e => {
                      if (e.isComposing) return;
                      if (e.key === 'Enter') e.currentTarget.blur();
                      if (e.key === 'Escape') { e.stopPropagation(); renaming = undefined; }
                    }} />
                {:else}
                  <!-- Drop a screen on another section to copy it there. -->
                  <!-- svelte-ignore a11y_no_static_element_interactions -->
                  <div draggable={!item.inherited}
                    ondragstart={e => {
                      if (!e.dataTransfer) return;
                      e.dataTransfer.effectAllowed = 'copy';
                      e.dataTransfer.setData('text/plain', name(item));
                      // Changing the list during dragstart can cancel the drag.
                      setTimeout(() => dragging = item);
                    }}
                    ondragend={() => setTimeout(() => dragging = undefined)}
                    class="group flex items-center rounded-xl hover:bg-base-100 has-aria-current:bg-black/[.035] dark:hover:bg-base-900 dark:has-aria-current:bg-white/[.045]">
                    <button class="flex min-h-7.5 min-w-0 flex-1 items-center gap-2 rounded-xl py-1 ps-3 pe-2 text-left md:ps-2"
                      title={name(item) + ' · ' + new Date(item.created_at).toLocaleString()} aria-current={!page && item.device === device && item.id === screen?.id ? 'true' : undefined}
                      onclick={() => selectScreen(item)}>
                      <span class="flex-1 truncate" dir="auto">{name(item)}</span>
                      {#if item.live}{@render onDisplay()}{/if}
                      {#if !item.inherited}<time class="text-[10px] text-base-500 group-hover:hidden group-focus-within:hidden pointer-coarse:hidden" datetime={item.created_at}>{shortDate(item.created_at)}</time>{/if}
                    </button>
                    {#if item.inherited}
                      <span class="me-2 text-[10px] text-base-500">Broadcast</span>
                    {:else}
                      <button class="me-1.5 grid size-5 shrink-0 place-items-center rounded-lg hover:text-black dark:hover:text-white more"
                        aria-label={'More options for ' + name(item)} aria-haspopup="menu" onclick={e => openMenu(e.currentTarget, item)}>
                        <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/more-horiz.svg)]"></span>
                      </button>
                    {/if}
                  </div>
                {/if}
              {:else}
                <p class="px-3 py-1 text-xs text-base-500 md:px-2">{search ? 'No matching screens' : 'No saved screens'}</p>
              {/each}
              {#if library.more}
                <button class="px-3 py-1 text-xs text-base-500 transition-colors hover:text-base-900 md:px-2 dark:hover:text-white"
                  aria-label={'Show more screens for ' + library.name} onclick={() => showMore(library.id)}>Show more</button>
              {/if}
            </Section>
          {:else}
            <p class="px-3 py-1 text-xs text-base-500 md:px-2">No matching screens</p>
          {/each}
        </div>
        <footer class="flex flex-col px-1 py-1 md:px-0">
          <button class="nav-item" aria-label="Sign out" onclick={() => location.reload()}>
            <span class="glyph mask-[url(iconoir/icons/log-out.svg)]"></span>Sign out
          </button>
        </footer>
      </div>
      <!-- A focusable separator is a keyboard-operated window splitter. -->
      <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
      <div role="separator" tabindex="0" aria-label="Resize sidebar" aria-orientation="vertical"
        aria-valuenow={sidebarWidth} aria-valuemin={minWidth} aria-valuemax={maxWidth}
        class="absolute inset-y-0 -end-1.5 hidden w-3 md:flex touch-none cursor-col-resize select-none justify-center text-transparent transition-colors outline-none after:w-px after:bg-current hover:text-base-200 focus-visible:text-base-400 dark:hover:text-base-800 dark:focus-visible:text-base-500"
        onpointerdown={e => {
          if (e.button !== 0 || drag) return;
          e.preventDefault();
          e.currentTarget.setPointerCapture(e.pointerId);
          drag = { pointer: e.pointerId, x: e.clientX, width: sidebarWidth };
        }}
        onpointermove={e => {
          if (drag?.pointer === e.pointerId) resizeSidebar(e.clientX - drag.x, drag.width);
        }}
        onlostpointercapture={e => {
          if (drag?.pointer !== e.pointerId) return;
          drag = undefined;
          saveWidth();
        }}
        onkeydown={e => {
          if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
          e.preventDefault();
          e.stopPropagation();
          resizeSidebar(e.key === 'ArrowLeft' ? -10 : 10);
          saveWidth();
        }}
      ></div>
    </aside>

    <div bind:this={menu} popover="auto" role="menu" aria-label="Screen options"
      class="popover w-44">
      {#if target}
        {#if !isLive(target)}
          <button class="option" role="menuitem" onclick={() => target && show(target)} disabled={publishing}>
            <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/chromecast.svg)]"></span> {showLabel(target)}
          </button>
        {/if}
        {#if target.device}
          <button class="option" role="menuitem" onclick={() => target && share(target)} disabled={publishing}>
            <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/multi-window.svg)]"></span> Show on all devices
          </button>
        {/if}
        <button class="option" role="menuitem" onclick={() => target && startRename(target)}>
          <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/edit-pencil.svg)]"></span>
          Rename
        </button>
        <button class="option" role="menuitem" onclick={() => {
          menu.hidePopover();
          if (!target) return;
          const item = target;
          selectScreen(item);
          editing = item;
        }}>
          <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/code.svg)]"></span>
          Edit HTML
        </button>
        <button class="option" role="menuitem" onclick={() => { menu.hidePopover(); confirmDelete.showModal(); }}>
          <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/trash.svg)]"></span>
          Delete
        </button>
      {/if}
    </div>

    {#if editing}
      <Editor {scope} state={liveState} stores={liveStores} id={editing.id} title={editing.title ?? ''} apiKey={key} {saved} close={() => editing = undefined} />
    {/if}

    <dialog bind:this={confirmDelete} aria-labelledby="delete-title" onclose={() => trigger?.focus()}
      class="panel">
      <h2 id="delete-title" class="mb-2 text-sm font-medium">Delete screen?</h2>
      {#if target}
        <p class="break-words text-base-600 dark:text-base-400">
          Permanently delete <span class="text-base-900 dark:text-base-100">{name(target)}</span> from {new Date(target.created_at).toLocaleString()}?
          {target.live ? 'It will stay on display until replaced, cleared or restarted.' : ''}
        </p>
      {/if}
      <div class="mt-4 flex justify-end gap-1.5">
        <button class="secondary" disabled={deleting} onclick={() => confirmDelete.close()}>Cancel</button>
        <button class="primary" disabled={deleting} onclick={remove}>Delete</button>
      </div>
    </dialog>

    <dialog bind:this={confirmShare} aria-labelledby="share-title" class="panel"
      oncancel={event => { if (publishing) event.preventDefault(); }} onclose={() => sharing = undefined}>
      {#if sharing}
        <h2 id="share-title" class="mb-2 break-words text-sm font-medium">Show on {sharing.to.id ? sharing.to.name : 'all devices'}?</h2>
        <p class="break-words text-base-600 dark:text-base-400">
          <span class="text-base-900 dark:text-base-100">{name(sharing.screen)}</span> will be copied to {sharing.to.name} and replace what {sharing.to.id ? 'it is showing. Its' : 'every screen is showing, including offline ones. Their'} saved screens are kept.
        </p>
        {#if /\bportal\b[\s\S]*\bstores\b/.test(sharing.content)}
          <p class="mt-2 text-base-900 dark:text-base-100">This screen appears to use shared stores. {sharing.to.id ? 'They won’t be attached to the copy' : 'Broadcasts can’t'}, so parts of it may not work.</p>
        {/if}
        {#if sharing.error}<p class="mt-2" role="alert">{sharing.error}</p>{/if}
        <div class="mt-4 flex flex-wrap justify-end gap-1.5">
          <button class="secondary" disabled={publishing} onclick={() => confirmShare.close()}>Cancel</button>
          <button class="secondary max-w-full truncate" disabled={publishing} onclick={() => saveShared(false)}>Save to {sharing.to.name} only</button>
          <button class="primary max-w-full truncate" disabled={publishing} onclick={() => saveShared(true)}>Show on {sharing.to.id ? sharing.to.name : 'all devices'}</button>
        </div>
      {/if}
    </dialog>

    <main class="relative flex min-w-0 flex-1 flex-col" inert={drawer}>
      <header class={['flex min-h-10 shrink-0 items-center gap-1.5 px-3 pt-2 pb-1 md:min-h-9 md:px-3.5 md:pt-1', !page && !screen && !error && active?.screen !== false && 'absolute inset-x-0 top-0']}>
        {#if !sidebarOpen}
          <button class="icon tip below start -ms-1" aria-label="Open sidebar" onclick={toggleSidebar}>
            <span class="glyph size-4 mask-[url(iconoir/icons/sidebar-expand.svg)]"></span>
          </button>
        {/if}
        {#if page}
          <nav aria-label="Breadcrumb" class="crumb">
            <button class="hover:text-base-900 dark:hover:text-white" onclick={() => changePage('')}>Admin</button>
            <span class="glyph mask-[url(iconoir/icons/nav-arrow-right.svg)]"></span>
            {#if store}
              <button class="hover:text-base-900 dark:hover:text-white" onclick={() => changePage('Stores')}>Stores</button>
              <span class="glyph mask-[url(iconoir/icons/nav-arrow-right.svg)]"></span>
              <h1>{store.name}</h1>
            {:else}<h1>{page}</h1>{/if}
          </nav>
        {:else}
          {#if screen}
            <h1 class="me-auto min-w-0 truncate text-base-900 dark:text-white" dir="auto">{name(screen)}</h1>
          {/if}
          {#if active?.screen === false}
            <h1 class="me-auto min-w-0 truncate text-base-900 dark:text-white">{active.name}</h1>
          {/if}
          {#if showPicker && !sidebarOpen}
            <div class="ms-auto min-w-0 max-w-[38%] text-xs text-base-600 dark:text-base-400">
              {@render devicePicker()}
            </div>
          {/if}
          {#if screen}
            {#if !screen.inherited}
              <button class="icon tip below end" aria-label="Edit HTML" onclick={() => editing = screen}>
                <span class="glyph size-4 mask-[url(iconoir/icons/code.svg)]"></span>
              </button>
            {/if}
            {#if !isLive(screen)}
              <button class="toolbar-action"
                onclick={() => show(screen)} disabled={!ready || publishing || !available}>
                <span aria-hidden="true" class="glyph size-3 mask-[url(iconoir/icons/chromecast.svg)]"></span>
                {showLabel(screen)}
              </button>
            {/if}
            {#if screen.device && !screen.inherited}
              <button class="toolbar-action" aria-label="Show on all devices" title="Show on all devices"
                onclick={() => share(screen)} disabled={publishing || !available}>
                <span aria-hidden="true" class="glyph size-3 mask-[url(iconoir/icons/multi-window.svg)]"></span>
                <span class="hidden sm:inline">Show on all devices</span>
              </button>
            {/if}
          {/if}
        {/if}
      </header>
      {#if error}<p role="alert" class="px-3.5 text-xs text-base-700 dark:text-base-300">{error}</p>{/if}
      {#if store}
        {#key store.id}<Store {store} apiKey={key} {authors} />{/key}
      {:else if page}
        {#key page}<AccessPanel {access} {page} {devices} apiKey={key} view={id => page === 'Stores' ? storeId = id : selectDevice(id)} />{/key}
      {:else if active?.screen === false && !loading}
        {const values = $derived(Object.entries(JSON.parse(liveState)))}
        {const record = $derived(access.paired.find(d => d.id === device))}
        <section class="min-h-0 flex-1 overflow-y-auto px-3 py-2 md:px-3.5" aria-label="State">
          {#if values.length}
            <dl class="text-xs">
              {#each values as [field, value] (field)}
                <div class="flex items-baseline gap-4 py-1.5">
                  <dt class="w-1/3 max-w-48 shrink-0 truncate text-base-600 dark:text-base-400" title={field}>{field}</dt>
                  <dd class="min-w-0 flex-1 font-mono break-words text-base-900 dark:text-white">{typeof value === 'string' ? value : JSON.stringify(value)}</dd>
                </div>
              {/each}
            </dl>
          {:else}
            <div class="empty"><h2>No state yet</h2><p>Values appear here when the device or an agent sends them.</p></div>
          {/if}
          {#if record?.last_seen && record.last_seen !== record.paired_at}<p class="mt-3 text-[11px] text-base-500">Last seen {new Date(record.last_seen).toLocaleString()}</p>{/if}
        </section>
      {:else if screen && !loading}
        <div class="grid min-h-0 flex-1 place-items-center overflow-auto px-3 py-1 [container-type:size] md:px-3.5 md:py-0">
          <div class="w-full min-w-0 max-w-[calc((100cqh-2.5rem)*16/9)] md:relative md:max-w-[calc((100cqh-4rem)*16/9)]">
            <Preview id={screen.id} scope={screen.inherited ? '' : scope} state={liveState} stores={liveStores} apiKey={key} bind:ready bind:duration />
            <div class="mt-1.5 flex items-center gap-0.5 text-xs text-base-600 md:absolute md:inset-x-0 dark:text-base-400">
              <time datetime={screen.created_at} class="mr-auto truncate">{date.format(posted)}, {time.format(posted)}{duration ? ' · ' + duration + 's' : ''}</time>
              <button class="icon tip" aria-label="Previous screen" disabled={index === 0} onclick={() => move(-1)}>
                <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/nav-arrow-left.svg)]"></span>
              </button>
              <span class="px-0.5 text-[11px] tabular-nums">{index+1} / {results.length}</span>
              <button class="icon tip end" aria-label="Next screen" disabled={index === results.length-1} onclick={() => move(1)}>
                <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/nav-arrow-right.svg)]"></span>
              </button>
            </div>
          </div>
        </div>
        {#if results.length > 1}
          <nav bind:this={strip} aria-label="Screen previews"
            class="flex shrink-0 snap-x gap-3 overflow-x-auto overscroll-x-contain px-4 pt-2 md:px-3.5 pb-[max(0.75rem,env(safe-area-inset-bottom))] [scrollbar-width:none]"
            onwheel={event => { if (!event.deltaX && !event.ctrlKey) event.currentTarget.scrollLeft += event.deltaY; }}>
            {#each results as item (item.id)}
              <button class="group w-24 shrink-0 snap-center text-left first:ml-auto last:mr-auto" aria-current={!page && item.id === screen.id ? 'true' : undefined}
                aria-label={name(item) + (item.live ? ' (on display)' : '')} onclick={() => selected = item.id}>
                <div class="rounded-md transition-opacity opacity-60 group-hover:opacity-100 group-aria-current:opacity-100">
                  <Preview id={item.id} scope={item.inherited ? '' : scope} state={liveState} stores={liveStores} apiKey={key} thumbnail />
                </div>
                <span class="mt-1.5 flex items-center gap-1 text-[11px] text-base-500 group-aria-current:text-base-900 dark:group-aria-current:text-base-100">
                  {#if item.live && !sidebarOpen}{@render onDisplay()}{/if}
                  <span class="truncate" dir="auto">{name(item)}</span>
                </span>
              </button>
            {/each}
          </nav>
        {/if}
      {:else if !available || loading}
        <div class="empty">{!available ? 'Device offline' : 'Loading…'}</div>
      {:else}
        <div class="m-auto w-full max-w-sm px-4 text-center">
          <h2 class="mb-1.5 text-sm text-base-900 dark:text-base-100">
            No saved screens yet
          </h2>
          <button class="text-xs leading-5 text-base-600 hover:underline dark:text-base-400"
            onclick={() => newScreen()}>
            Create screen
          </button>
        </div>
      {/if}
    </main>
  </div>
{/if}
