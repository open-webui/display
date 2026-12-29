<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import { ago } from './Access.svelte';

  // Load CodeMirror only when a store is open.
  const editor = import('./CodeEditor.svelte');

  type Item = { id: string; value: unknown };

  let { store, apiKey, authors }: { store: { id: string; name: string }; apiKey: string; authors: Map<string, string> } = $props();

  const path = $derived('/stores/' + store.id);
  let data = $state.raw<Record<string, unknown>>({});
  let rev = $state('');
  let changed = $state.raw({ at: '', by: '' });
  let status = $state('Loading…');
  let refreshing = $state(false);
  let search = $state('');
  let shown = $state(100);
  let now = $state(Date.now());
  const query = $derived(search.trim().toLowerCase());
  const rows = $derived(Object.entries(data).map(([id, value]): Item => ({ id, value })).sort((a, b) => a.id < b.id ? -1 : 1));
  const matches = $derived(query ? rows.filter(row => (row.id + ' ' + JSON.stringify(row.value)).toLowerCase().includes(query)) : rows);

  let dialog: HTMLDialogElement;
  let confirmDelete: HTMLDialogElement;
  let editing = $state(false);
  let id = $state('');
  let existing = $state(false);
  // The value this draft started from. Undefined means the item did not exist.
  let base = $state<string>();
  let original = $state('');
  let draft = $state('');
  let error = $state('');
  let busy = $state(false);
  let target = $state<Item>();

  const read = (key: string) => Object.hasOwn(data, key) ? format(data[key]) : undefined;
  const latest = $derived(existing ? read(id) : undefined);
  let compare = $state(false);
  const conflict = $derived(editing && existing && !busy && latest !== base);
  const dirty = $derived(draft !== original);
  const problem = $derived.by(() => {
    try {
      return empty(JSON.parse(draft)) ? 'Null removes a field, so it can’t be saved. Leave the field out instead.' : '';
    } catch (e) {
      return 'Invalid JSON: ' + (e instanceof Error ? e.message.replace(/ in JSON at position \d+/, '') : e);
    }
  });

  const author = (value?: string) => authors.get(value ?? '') ?? (value === 'admin' ? 'Admin' : value === 'agent' ? 'Agent' : 'Someone');
  const format = (value: unknown) => JSON.stringify(value, null, 2);
  const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value);
  const empty = (value: unknown): boolean => value === null || object(value) && Object.values(value).some(empty);
  // Send only what changed, so edits made elsewhere to other fields are kept.
  function difference(from: unknown, to: unknown): unknown {
    if (!object(from) || !object(to)) return to;
    return Object.fromEntries([
      ...Object.keys(from).filter(key => !Object.hasOwn(to, key)).map(key => [key, null]),
      ...Object.keys(to).filter(key => !Object.hasOwn(from, key) || format(from[key]) !== format(to[key]))
        .map(key => [key, Object.hasOwn(from, key) ? difference(from[key], to[key]) : to[key]])
    ]);
  }
  // JSON.parse rounds these, so saving would silently change them.
  function rounded(value: unknown): boolean {
    if (typeof value === 'number') return Number.isInteger(value) && !Number.isSafeInteger(value);
    return !!value && typeof value === 'object' && Object.values(value).some(rounded);
  }
  const locked = $derived(existing && rounded(data[id]));

  onMount(() => {
    const controller = new AbortController();
    const timer = setInterval(() => now = Date.now(), 30000);
    void follow(controller.signal);
    return () => { controller.abort(); clearInterval(timer); };
  });

  async function refresh(signal?: AbortSignal, wait = false, force = false) {
    const response = await fetch(path + (wait ? '?timeout=30&since=' + rev : ''), {
      headers: { 'X-API-Key': apiKey }, redirect: 'error', signal
    });
    if (!response.ok) throw Error();
    const next = await response.json();
    const version = response.headers.get('ETag')?.match(/\d+/)?.[0] ?? '0';
    if (!force && rev && Number(version) <= Number(rev)) return;
    data = next;
    rev = version;
    changed = { at: response.headers.get('X-Updated-At') ?? '', by: response.headers.get('X-Updated-By') ?? '' };
    now = Date.now();
  }

  /** Read the store again now, whatever revision is shown. */
  async function reload() {
    refreshing = true;
    // Turn long enough to be seen, even when the store loads at once.
    const turn = new Promise(resolve => setTimeout(resolve, 500));
    try {
      await refresh(AbortSignal.timeout(10000), false, true);
      status = '';
    } catch {
      status = 'Could not refresh';
    }
    await turn;
    refreshing = false;
  }

  async function follow(signal: AbortSignal) {
    while (!signal.aborted) {
      try {
        await refresh(signal, !!rev && !status);
        status = '';
      } catch {
        if (signal.aborted) return;
        status = 'Reconnecting…';
        await new Promise(resolve => setTimeout(resolve, 2000));
      }
    }
  }

  // Keep an untouched editor current. Never replace text that someone is editing.
  $effect(() => {
    if (conflict && !dirty && latest !== undefined) load(latest);
  });

  $effect(() => {
    void [draft, id];
    untrack(() => error = '');
  });

  function reformat() {
    if (!problem && !locked) draft = format(JSON.parse(draft));
  }

  function load(text: string) {
    base = original = draft = text;
    error = '';
  }

  function open(item?: Item) {
    existing = !!item;
    id = item?.id ?? '';
    base = undefined;
    original = draft = '{\n  \n}';
    error = '';
    if (item) load(format(item.value));
    editing = true;
    compare = false;
    dialog.showModal();
  }

  function keepMine() {
    base = latest;
    error = '';
  }

  /** Replace one item, or delete it. Returns false if someone changed it first. */
  async function write(key: string, from: string | undefined, to?: unknown) {
    busy = true;
    error = '';
    try {
      for (let attempt = 0; attempt < 5; attempt++) {
        if (read(key) !== from) return false;
        const change = to === undefined ? null : from === undefined ? to : difference(data[key], to);
        const response = await fetch(path + '?rev=' + rev, {
          method: 'PATCH', redirect: 'error', headers: { 'X-API-Key': apiKey, 'Content-Type': 'application/json' },
          body: JSON.stringify(Object.fromEntries([[key, change]]))
        });
        if (response.ok) return true;
        if (response.status !== 409) {
          const { detail } = await response.json();
          error = typeof detail === 'string' ? detail : 'Check the entered details.';
          return;
        }
        // Another item may have changed. Retry unless it was this one.
        await refresh();
      }
      error = 'This store is changing too quickly. Try again.';
    } catch {
      error = 'Could not save changes. Try again.';
    } finally {
      busy = false;
    }
  }

  async function save() {
    if (busy || problem || locked || conflict || !id || (existing && !dirty && base !== undefined)) return;
    const saved = await write(id, base, JSON.parse(draft));
    if (saved) dialog.close();
    else if (saved === false) error = existing ? 'This item just changed. Nothing was saved.' : 'An item with this name already exists.';
  }

  async function remove() {
    if (!target || busy) return;
    const { id } = target;
    const removed = await write(id, format(target.value));
    if (removed || (removed === false && !Object.hasOwn(data, id))) confirmDelete.close();
    else if (removed === false) {
      target = { id, value: data[id] };
      error = 'This item just changed. Check it before deleting.';
    }
  }
</script>

<section class="@container flex min-h-0 flex-1 flex-col overflow-y-auto px-3 pb-8 md:px-1.5">
  <div class="sticky top-0 z-10 flex h-10 shrink-0 items-center gap-1 bg-white pb-2 md:mx-2 md:h-9 md:pb-1 dark:bg-base-900">
    <label class="flex h-full min-w-0 flex-1 items-center gap-2 text-base-400 dark:text-base-500">
      <span class="glyph mask-[url(iconoir/icons/search.svg)]"></span>
      <input type="search" bind:value={search} placeholder="Search" aria-label={'Search ' + store.name}
        class="min-w-0 flex-1 bg-transparent text-[13px] text-base-800 outline-hidden placeholder:text-base-400 dark:text-base-100 dark:placeholder:text-base-500" />
    </label>
    {#if rows.length || (rev && rev !== '0')}
      <span role="status" class="shrink-0 px-1 text-xs text-base-500" title={changed.at && new Date(changed.at).toLocaleString()}>
        {status || `${author(changed.by)} · ${ago(changed.at, now)}`}
      </span>
    {/if}
    <button class="icon tip below end me-1" aria-label="Refresh" disabled={refreshing} onclick={reload}>
      <span class={['glyph size-3 mask-[url(iconoir/icons/refresh.svg)]', refreshing && 'motion-safe:animate-spin']}></span>
    </button>
    <button class="toolbar-action" onclick={() => open()}>
      <span aria-hidden="true" class="glyph size-3 mask-[url(iconoir/icons/plus.svg)]"></span>Add item
    </button>
  </div>

  {#if matches.length}
    <table aria-label={'Items in ' + store.name} class="w-full table-fixed text-start text-xs text-base-600 dark:text-base-400">
      <thead class="text-start text-base-800 uppercase dark:text-base-200">
        <tr>
          <th scope="col" class="@lg:w-1/4">Name</th>
          <th scope="col" class="hidden @lg:table-cell">Contents</th>
          <th scope="col" class="w-9 pointer-coarse:w-12"><span class="sr-only">Actions</span></th>
        </tr>
      </thead>
      <tbody>
        {#each matches.slice(0, shown) as row (row.id)}
          {const text = $derived(JSON.stringify(row.value).slice(0, 300))}
          <tr class="hover:bg-base-50 focus-within:bg-base-50 dark:hover:bg-base-850/50 dark:focus-within:bg-base-850/50">
            <td>
              <button class="block w-full text-start" aria-label={'Edit ' + row.id} onclick={() => open(row)}>
                <span class="block truncate text-base-900 hover:underline dark:text-white" title={row.id}>{row.id}</span>
                <span class="block truncate font-mono text-[11px] @lg:hidden">{text}</span>
              </button>
            </td>
            <td class="hidden truncate font-mono text-[11px] @lg:table-cell">{text}</td>
            <td>
              <button class="icon pointer-coarse:size-9" aria-label={'Delete ' + row.id}
                onclick={() => { target = row; error = ''; confirmDelete.showModal(); }}>
                <span class="glyph mask-[url(iconoir/icons/trash.svg)]"></span>
              </button>
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
    {#if matches.length > shown}
      <button class="secondary mx-auto mt-3" onclick={() => shown += 100}>Show more</button>
    {/if}
  {:else if query}
    <div class="empty"><h2>No results</h2><button class="secondary" onclick={() => search = ''}>Clear search</button></div>
  {:else if status}
    <div class="empty" role="status">{status}</div>
  {:else}
    <div class="empty">
      <h2>No items yet</h2>
      <p>Items you, your agents or your screens add will appear here.</p>
    </div>
  {/if}
</section>

<dialog bind:this={dialog} aria-labelledby="item-title" class="panel w-[44rem]"
  oncancel={e => { if (busy) e.preventDefault(); }} onclose={() => { if (!dialog.open) editing = false; }}>
  {#if editing}
    <form class="flex h-[min(80dvh,36rem)] flex-col" onsubmit={e => { e.preventDefault(); void save(); }}>
      <header class="mb-2.5 flex items-start gap-4">
        <div class="min-w-0 flex-1">
          <h2 id="item-title" class={existing ? 'truncate text-sm font-medium' : 'sr-only'}>{existing ? id : 'Add item'}</h2>
          {#if !existing}
            <input class="block w-full bg-transparent text-sm font-medium outline-hidden placeholder:text-base-400 dark:placeholder:text-base-600"
              aria-label="Item name" placeholder="Item name" required maxlength="256" autocomplete="off" {@attach node => node.focus()}
              autocapitalize="off" spellcheck="false" bind:value={id} />
          {/if}
          <p class="truncate text-xs text-base-500">
            {store.name}
          </p>
        </div>
        <button type="button" class="icon -me-1" aria-label="Close editor" disabled={busy} onclick={() => dialog.close()}>
          <span class="glyph size-4 mask-[url(iconoir/icons/xmark.svg)]"></span>
        </button>
      </header>
      {#if conflict && (dirty || latest === undefined)}
        <div role="alert" class="mb-2.5 shrink-0 rounded-2xl border border-base-100/80 px-3 py-2 text-xs dark:border-base-850">
          <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
            <p class="min-w-48 flex-1">
              This item was {latest === undefined ? 'deleted' : 'changed'} while you had it open.
            </p>
            <div class="flex items-center gap-3 text-base-600 dark:text-base-400">
              {#if latest !== undefined}<button type="button" class="hover:text-base-900 hover:underline dark:hover:text-white" onclick={() => load(latest)}>Use latest</button>{/if}
              <button type="button" class="hover:text-base-900 hover:underline dark:hover:text-white" onclick={keepMine}>{latest === undefined ? 'Add it back' : 'Keep mine'}</button>
              {#if latest !== undefined}
                <button type="button" class="icon -me-1" aria-label="Latest version" title="Latest version" aria-expanded={compare} onclick={() => compare = !compare}>
                  <span class={['glyph size-3 mask-[url(iconoir/icons/nav-arrow-down.svg)]', compare && 'rotate-180']}></span>
                </button>
              {/if}
            </div>
          </div>
          {#if latest !== undefined && compare}
            <pre class="mt-1 max-h-32 overflow-auto font-mono leading-5">{latest}</pre>
          {/if}
        </div>
      {/if}
      <div class="min-h-0 flex-1 overflow-hidden rounded-2xl border border-base-100/80 bg-base-50/60 py-1 dark:border-base-850 dark:bg-base-950/40">
        {#await editor then { default: CodeEditor }}
          <CodeEditor bind:value={draft} language="json" label="Item JSON" readonly={busy || locked} autofocus={existing} {save} />
        {:catch}
          <p role="alert" class="p-3 text-xs">Could not load the editor. Reload the page.</p>
        {/await}
      </div>
      <footer class="mt-3 flex shrink-0 items-center gap-3 text-xs">
        <button type="button" class="shrink-0 text-base-500 hover:text-base-900 hover:underline disabled:no-underline dark:hover:text-white"
          disabled={!!problem || locked || busy} onclick={reformat}>Format</button>
        <p role="status" class={['min-w-0 flex-1 truncate', (error || problem) && 'text-red-500 dark:text-red-400']} title={error || problem}>
          {locked ? 'This item has numbers too large to edit here. Use the API.' : error || problem}
        </p>
        <div class="flex shrink-0 items-center gap-1.5">
          <button type="button" class="secondary" disabled={busy} onclick={() => dialog.close()}>Cancel</button>
          <button class="primary" disabled={busy || !!problem || locked || conflict || (existing && !dirty && base !== undefined)}>{existing ? 'Save' : 'Add'}</button>
        </div>
      </footer>
    </form>
  {/if}
</dialog>

<dialog bind:this={confirmDelete} aria-labelledby="delete-item" class="panel" oncancel={e => { if (busy) e.preventDefault(); }}>
  <h2 id="delete-item" class="mb-2 text-sm font-medium">Delete item?</h2>
  {#if target}
    <p class="break-words text-base-600 dark:text-base-400">
      Permanently delete <span class="text-base-900 dark:text-base-100">{target.id}</span> from {store.name}? Attached screens update immediately.
    </p>
    <pre class="mt-2 max-h-40 overflow-auto rounded-xl bg-base-50 p-3 font-mono text-[11px] leading-4 dark:bg-base-950">{format(target.value)}</pre>
  {/if}
  {#if error}<p role="alert" class="mt-3 text-xs">{error}</p>{/if}
  <div class="mt-4 flex justify-end gap-1.5">
    <button class="secondary" disabled={busy} onclick={() => confirmDelete.close()}>Cancel</button>
    <button class="primary" disabled={busy} onclick={remove}>Delete</button>
  </div>
</dialog>

<style>
  th, td { padding: .375rem .5rem; text-align: start; font-weight: 400 }
  td:first-child { border-radius: .75rem 0 0 .75rem }
  td:last-child { border-radius: 0 .75rem .75rem 0; padding-inline: .375rem }
</style>
