<script lang="ts">
  import { EventSource } from 'eventsource';
  import { onMount, tick } from 'svelte';
  import { MediaQuery } from 'svelte/reactivity';
  import Editor from './Editor.svelte';
  import SignIn from './SignIn.svelte';
  import logo from '$lib/open-webui.png';
  import Preview from './Preview.svelte';

  type Screen = { id: number; title: string | null; created_at: string; live: boolean; inherited?: boolean };
  type Viewer = { id: string; name: string; online: boolean };
  let viewers = $state<Viewer[]>([]);
  let viewer = $state('');
  let overrides = $state(false);
  let liveData = $state('null');
  const scope = $derived(viewer ? '?viewer=' + viewer : '');
  const active = $derived(viewers.find(v => v.id === viewer));
  const available = $derived(!viewer || !!active);

  function label(item: Viewer) {
    const duplicate = viewers.some(v => v.id !== item.id && v.name.toLowerCase() === item.name.toLowerCase());
    return item.name + (duplicate || item.name === 'All screens' ? ' · ' + item.id.slice(0, 6) : '') + (item.online ? '' : ' · Offline');
  }

  function isLive(item: Screen) {
    return item.live && (!!viewer || !overrides);
  }

  function showLabel(item: Screen) {
    return isLive(item) ? 'Live' : item.live ? 'Show on all screens' : 'Set live';
  }

  const date = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' });
  const time = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });
  let key = $state('');
  let screens = $state<Screen[] | null>(null);
  let selected = $state<number>();
  let query = $state('');
  let loading = $state(false);
  let publishing = $state(false);
  let menu = $state<HTMLDivElement>()!;
  let confirmDelete = $state<HTMLDialogElement>()!;
  let editing = $state<Partial<Screen>>();
  let renaming = $state<number>();
  let title = $state('');
  let titleInput = $state<HTMLInputElement>();
  let target = $state<Screen>();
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
  let list = $state<HTMLDivElement>();
  let strip = $state<HTMLElement>();

  const name = (screen: Screen) => screen.title || 'Untitled screen';
  const results = $derived((screens ?? []).filter(s => name(s).toLowerCase().includes(query.trim().toLowerCase())));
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

  function selectViewer(id: string) {
    if (id === viewer) return;
    stream?.close();
    viewer = id;
    screens = [];
    selected = undefined;
    target = undefined;
    renaming = undefined;
    ready = false;
    query = '';
    drawer = false;
    signIn();
  }

  function signIn() {
    if (loading) return;
    loading = true;
    error = '';
    const source = new EventSource('/portal/history/events?admin=true' + (viewer ? '&viewer=' + viewer : ''), {
      fetch: (url, init) => fetch(url, {
        ...init, redirect: 'error', headers: { ...init.headers, 'X-API-Key': key }
      })
    });
    stream = source;
    source.onmessage = event => {
      if (stream !== source) return;
      const snapshot = JSON.parse(event.data);
      viewers = snapshot.viewers;
      overrides = snapshot.overrides;
      liveData = JSON.stringify(snapshot.data);
      const entries: Screen[] = snapshot.screens;
      if (snapshot.inherited) entries.unshift({ ...snapshot.inherited, inherited: true, live: true });
      if (!entries.some(s => s.id === selected)) selected = entries.find(s => s.live)?.id ?? entries[0]?.id;
      if (target) {
        target = entries.find(s => s.id === target?.id);
        if (!target) {
          menu.hidePopover();
          confirmDelete.close();
        }
      }
      screens = entries;
      loading = false;
      error = '';
    };
    source.onerror = event => {
      if (stream !== source) return;
      if (event.code === 401 || event.code === 403 || !screens || stream?.readyState === EventSource.CLOSED) {
        stream?.close();
        screens = null;
        loading = false;
        viewer = '';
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
    renaming = item.id;
    title = item.title ?? '';
    await tick();
    titleInput?.select();
  }

  async function rename(item: Screen) {
    if (renaming !== item.id) return;
    renaming = undefined;
    const value = title.trim();
    if (!value || value === item.title) return;
    try {
      const response = await fetch('/portal/history/' + item.id + scope, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json', 'X-API-Key': key },
        body: JSON.stringify({ title: value })
      });
      if (!response.ok) throw Error();
      if (!value.toLowerCase().includes(query.trim().toLowerCase())) query = '';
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
      const response = await fetch('/portal/history/' + target.id + scope, {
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
    if (publishing || isLive(item) || !available) return;
    menu.hidePopover();
    publishing = true;
    try {
      const response = await fetch('/portal/history/' + item.id + scope, {
        method: 'POST', headers: { 'X-API-Key': key }
      });
      if (!response.ok) throw Error();
      publishing = false;
      selected = item.id;
      drawer = false;
    } catch {
      error = 'Could not show this screen. Try again.';
      publishing = false;
    }
  }

  async function move(offset: number) {
    if (!results[index + offset]) return;
    selected = results[index + offset].id;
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
    if (event.target instanceof HTMLSelectElement || confirmDelete?.open || editing || renaming) return;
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
      const width = Number(localStorage.getItem('sidebarWidth'));
      if (width >= minWidth && width <= maxWidth) sidebarWidth = width;
    } catch {}
    let theme;
    try { theme = localStorage.getItem('theme'); } catch {}
    document.documentElement.classList.toggle('dark', theme ? theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches);
    return () => stream?.close();
  });
</script>

<svelte:head><title>Portal · Admin</title></svelte:head>
<svelte:window onkeydown={navigate} />

{#if !screens}
  <SignIn bind:key {loading} {error} {signIn} />
{:else}
  <div class="admin flex h-dvh bg-white text-[13px] leading-5 text-base-700 dark:bg-base-900 dark:text-base-300">
    {#if drawer}
      <button class="fixed inset-0 z-10 bg-black/40 md:hidden" aria-label="Dismiss sidebar" onclick={() => drawer = false}></button>
    {/if}
    <aside style:--sidebar-width={sidebarWidth + 'px'}
      class={['fixed inset-y-0 left-0 z-20 w-[min(380px,100vw-40px)] shrink-0 flex-col border-e border-base-50 bg-base-50 dark:border-base-850/30 dark:bg-base-950 md:relative md:w-(--sidebar-width) md:border-e-0',
      drawer ? 'flex' : 'hidden', !collapsed && 'md:flex']}>
      <div class="flex h-[38px] shrink-0 items-center gap-1 px-1">
        <a class="tip below start mr-auto grid size-8.5 place-items-center rounded-xl hover:bg-base-100 dark:hover:bg-base-900"
          href="/" target="_blank" rel="noopener" aria-label="Open Portal viewer">
          <img src={logo} class="size-5 rounded-full dark:invert" alt="" />
        </a>
        <button class="icon tip below start size-7.5" aria-label="Close sidebar"
          onclick={() => { if (desktop.current) collapsed = true; else drawer = false; }}>
          <span aria-hidden="true" class="glyph size-4 mask-[url(iconoir/icons/sidebar-collapse.svg)]"></span>
        </button>
      </div>
      <div class="flex min-h-0 flex-1 flex-col px-1 pb-1">
        <label class="mx-1 mt-1 flex h-7 shrink-0 items-center gap-1.5 rounded-lg border border-base-100/50 bg-white px-2 text-xs text-base-400 transition-colors focus-within:border-blue-400 dark:border-white/[.04] dark:bg-base-900 dark:text-base-600 dark:focus-within:border-blue-500">
          <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/search.svg)]"></span>
          <input type="search" aria-label="Search screens" placeholder="Search" bind:value={query}
            class="min-w-0 flex-1 bg-transparent text-xs text-base-700 outline-hidden placeholder:text-base-300 dark:text-base-300 dark:placeholder:text-base-700" />
        </label>
        <div class="mt-3 flex items-center justify-between ps-2.5 pe-1 text-xs text-base-500">
          <h2>Saved screens</h2>
          <button class="icon tip end" aria-label="New screen" disabled={loading || !available} onclick={() => editing = {}}>
            <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/plus.svg)]"></span>
          </button>
        </div>
        <div class="min-h-0 flex-1 overflow-y-auto [scrollbar-width:none]" bind:this={list}>
          {#each results as item (item.id)}
            {#if renaming === item.id}
              <input bind:this={titleInput} bind:value={title} aria-label="Rename screen" maxlength="120"
                class="h-8 w-full rounded-xl bg-black/[.035] px-[11px] outline-none dark:bg-white/[.045]"
                onblur={() => rename(item)} onkeydown={e => {
                  if (e.isComposing) return;
                  if (e.key === 'Enter') e.currentTarget.blur();
                  if (e.key === 'Escape') { e.stopPropagation(); renaming = undefined; }
                }} />
            {:else}
              <div class="group flex items-center rounded-xl hover:bg-base-100 has-aria-current:bg-black/[.035] dark:hover:bg-base-900 dark:has-aria-current:bg-white/[.045]">
                <button class="flex min-h-8 min-w-0 flex-1 items-center gap-2 rounded-xl py-1.5 ps-[11px] pe-2 text-left"
                  title={name(item) + ' · ' + new Date(item.created_at).toLocaleString()} aria-current={item.id === screen.id ? 'true' : undefined}
                  onclick={() => { selected = item.id; drawer = false; }}>
                  <span class="flex-1 truncate" dir="auto">{name(item)}</span>
                  {#if item.live}
                    <span class="size-1.5 rounded-full bg-emerald-500"><span class="sr-only">Live</span></span>
                  {/if}
                  <time class="text-[10px] text-base-500 group-hover:hidden group-focus-within:hidden pointer-coarse:hidden" datetime={item.created_at}>{shortDate(item.created_at)}</time>
                </button>
                {#if item.inherited}
                  <span class="me-2 text-[10px] text-base-500">All screens</span>
                {:else}
                  <button class="me-1.5 grid size-5 shrink-0 place-items-center rounded-lg hover:text-black dark:hover:text-white more"
                    aria-label={'More options for ' + name(item)} aria-haspopup="menu" onclick={e => openMenu(e.currentTarget, item)}>
                    <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/more-horiz.svg)]"></span>
                  </button>
                {/if}
              </div>
            {/if}
          {:else}
            <div class="px-2.5 py-1 text-xs text-base-500">{screens.length ? 'No matching screens' : 'No saved screens yet'}</div>
          {/each}
        </div>
        <footer class="flex px-1 py-1">
          <button class="icon tip start" aria-label="Sign out" onclick={() => location.reload()}>
            <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/log-out.svg)]"></span>
          </button>
        </footer>
      </div>
      <!-- A focusable separator is a keyboard-operated window splitter. -->
      <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
      <div role="separator" tabindex="0" aria-label="Resize sidebar" aria-orientation="vertical"
        aria-valuenow={sidebarWidth} aria-valuemin={minWidth} aria-valuemax={maxWidth}
        class="absolute inset-y-0 -end-1.5 hidden w-3 md:flex touch-none cursor-col-resize select-none justify-center text-base-50 transition-colors outline-none after:w-px after:bg-current hover:text-base-200 focus-visible:text-base-400 dark:text-base-850/30 dark:hover:text-base-800 dark:focus-visible:text-base-500"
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
      class="fixed inset-auto m-0 w-[166px] rounded-xl border border-base-100 bg-white p-0.5 text-[13px] text-base-800 shadow-lg dark:border-base-800 dark:bg-base-850 dark:text-white">
      {#if target}
        <button class="option" role="menuitem" onclick={() => target && show(target)} disabled={publishing || isLive(target)}>
          <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/chromecast.svg)]"></span> {showLabel(target)}
        </button>
        <button class="option" role="menuitem" onclick={() => target && startRename(target)}>
          <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/edit-pencil.svg)]"></span>
          Rename
        </button>
        <button class="option" role="menuitem" onclick={() => { menu.hidePopover(); editing = target; }}>
          <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/code.svg)]"></span>
          Edit HTML
        </button>
        <hr class="mx-1 my-0.5 border-base-100 dark:border-base-800" />
        <button class="option" role="menuitem" onclick={() => { menu.hidePopover(); confirmDelete.showModal(); }}>
          <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/trash.svg)]"></span>
          Delete
        </button>
      {/if}
    </div>

    {#if editing}
      <Editor {scope} id={editing.id} title={editing.title ?? ''} apiKey={key} {saved} close={() => editing = undefined} />
    {/if}

    <dialog bind:this={confirmDelete} aria-labelledby="delete-title" onclose={() => trigger?.focus()}
      class="m-auto w-[32rem] max-w-[calc(100vw-1rem)] rounded-3xl border border-white bg-white p-5 text-sm text-base-900 shadow-xl backdrop:bg-black/50 dark:border-base-900 dark:bg-base-950 dark:text-base-200">
      <h2 id="delete-title" class="mb-2.5 font-medium">Delete screen?</h2>
      {#if target}
        <p class="break-words text-base-600 dark:text-base-400">
          Permanently delete <span class="text-base-900 dark:text-base-100">{name(target)}</span> from {new Date(target.created_at).toLocaleString()}?
          {target.live ? 'It will stay on display until replaced, cleared or restarted.' : ''}
        </p>
      {/if}
      <div class="mt-5 flex gap-1.5 text-xs">
        <button class="h-7 flex-1 rounded-lg bg-base-100 hover:bg-base-100/70 dark:bg-base-850 dark:hover:bg-base-850/60" disabled={deleting} onclick={() => confirmDelete.close()}>Cancel</button>
        <button class="h-7 flex-1 rounded-lg bg-base-900 text-white hover:bg-black dark:bg-base-100 dark:text-base-900 dark:hover:bg-white" disabled={deleting} onclick={remove}>Delete</button>
      </div>
    </dialog>

    <main class="flex min-w-0 flex-1 flex-col" inert={drawer}>
      <header class="flex h-10 shrink-0 items-center gap-1 px-2.5">
        <button class={['icon tip below start', !collapsed && 'md:hidden']} aria-label="Open sidebar"
          onclick={() => { if (desktop.current) collapsed = false; else drawer = true; }}>
          <span aria-hidden="true" class="glyph size-4 mask-[url(iconoir/icons/sidebar-expand.svg)]"></span>
        </button>
        <h1 class="truncate px-1 text-sm font-normal text-base-900 dark:text-base-100" dir="auto">{screen ? name(screen) : 'Saved screens'}</h1>
        <label class="relative ml-auto flex h-7 max-w-[55%] shrink-0 items-center gap-1 rounded-lg px-2 text-xs hover:bg-base-50 focus-within:bg-base-50 dark:hover:bg-base-850 dark:focus-within:bg-base-850">
          <span class="truncate">{active ? label(active) : viewer ? 'Viewer offline' : 'All screens'}</span>
          <span aria-hidden="true" class="glyph shrink-0 mask-[url(iconoir/icons/nav-arrow-down.svg)]"></span>
          <select aria-label="Viewer" value={viewer} disabled={loading || publishing || deleting || !!editing}
            class="absolute inset-0 w-full cursor-pointer opacity-0" onchange={e => selectViewer(e.currentTarget.value)}>
            <option value="">All screens</option>
            {#each viewers as item (item.id)}
              <option value={item.id}>{label(item)}</option>
            {/each}
            {#if !available}<option value={viewer} disabled>Viewer offline</option>{/if}
          </select>
        </label>
      </header>
      {#if error}<p role="alert" class="px-3.5 text-xs text-base-700 dark:text-base-300">{error}</p>{/if}
      {#if screen}
        <div class="grid min-h-0 flex-1 place-items-center overflow-auto px-3.5 [container-type:size]">
          <div class="w-full min-w-0 max-w-[calc((100cqh-2.5rem)*16/9)]">
            <Preview id={screen.id} scope={screen.inherited ? '' : scope} data={screen.live ? liveData : 'null'} apiKey={key} bind:ready bind:duration />
            <div class="mt-1.5 flex items-center gap-0.5 text-xs text-base-600 dark:text-base-400">
              <time datetime={screen.created_at} class="mr-auto truncate">{date.format(posted)}, {time.format(posted)}{duration ? ' · ' + duration + 's' : ''}</time>
              <button class="icon tip" aria-label="Previous screen" disabled={index === 0} onclick={() => move(-1)}>
                <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/nav-arrow-left.svg)]"></span>
              </button>
              <span class="px-0.5 text-[11px] tabular-nums">{index+1} / {results.length}</span>
              <button class="icon tip end" aria-label="Next screen" disabled={index === results.length-1} onclick={() => move(1)}>
                <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/nav-arrow-right.svg)]"></span>
              </button>
              <button class={['icon tip end ml-1.5', isLive(screen) && 'text-emerald-500! opacity-100!']}
                aria-label={showLabel(screen)} onclick={() => show(screen)} disabled={!ready || publishing || isLive(screen) || !available}>
                <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/chromecast.svg)]"></span>
              </button>
            </div>
          </div>
        </div>
        {#if results.length > 1}
          <nav bind:this={strip} aria-label="Screen previews"
            class="flex shrink-0 snap-x gap-3 overflow-x-auto overscroll-x-contain px-4 pt-2 pb-[max(0.75rem,env(safe-area-inset-bottom))] [scrollbar-width:none]"
            onwheel={event => { if (!event.deltaX && !event.ctrlKey) event.currentTarget.scrollLeft += event.deltaY; }}>
            {#each results as item (item.id)}
              <button class="group w-24 shrink-0 snap-center text-left first:ml-auto last:mr-auto" aria-current={item.id === screen.id ? 'true' : undefined}
                aria-label={name(item) + (item.live ? ' (live)' : '')} onclick={() => selected = item.id}>
                <div class="rounded-md ring-base-800 ring-offset-2 ring-offset-white group-aria-current:ring-2 dark:ring-base-100 dark:ring-offset-base-900">
                  <Preview id={item.id} scope={item.inherited ? '' : scope} data={item.live ? liveData : 'null'} apiKey={key} thumbnail />
                </div>
                <span class="mt-1.5 flex items-center gap-1 text-[11px] text-base-500 group-aria-current:text-base-900 dark:group-aria-current:text-base-100">
                  {#if item.live}<span class="size-1.5 shrink-0 rounded-full bg-emerald-500"></span>{/if}
                  <span class="truncate" dir="auto">{name(item)}</span>
                </span>
              </button>
            {/each}
          </nav>
        {/if}
      {:else}
        <div class="m-auto text-center text-xs text-base-500">
          {#if !available}Viewer offline
          {:else if loading}Loading…
          {:else if screens.length}No matching screens
          {:else}
            <p>No saved screens yet</p>
            <button class="mt-2 font-medium text-base-800 hover:underline dark:text-base-200" onclick={() => editing = {}}>Create screen</button>
          {/if}
        </div>
      {/if}
    </main>
  </div>
{/if}
