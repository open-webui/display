<script module lang="ts">
  type Item = { id: string; name: string };
  type Device = Item & { browser?: string; tags?: string[]; online: boolean; last_seen?: string; paired_at?: string; image?: object | null; screen?: boolean; key?: boolean; cast?: { name: string } | null };
  type Level = 'read' | 'write';
  type ApiKey = Item & { created_at: string; devices: string[]; stores: Level | Record<string, Level>; expires_at: string | null };
  type Store = Item & { created_at: string };
  export type Access = {
    required: boolean;
    pending: (Item & { code: string; browser: string; ip: string; previous: boolean })[];
    paired: Device[];
    keys: ApiKey[];
    stores: Store[];
  };

  export function ago(value: string, current: number) {
    const minutes = Math.max(0, Math.floor((current - Date.parse(value)) / 60000));
    if (minutes < 1) return 'Just now';
    if (minutes < 60) return minutes + 'm ago';
    if (minutes < 1440) return Math.floor(minutes / 60) + 'h ago';
    return new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
  }
</script>

<script lang="ts">
  import { tick } from 'svelte';
  import AddDevice from './AddDevice.svelte';
  import Tags from './Tags.svelte';

  let { page, access, devices: connected, apiKey, view }: {
    page: 'Devices' | 'API Keys' | 'Stores'; access: Access; devices: Device[];
    apiKey: string; view: (id: string) => void;
  } = $props();

  const devices = $derived(access.required ? access.paired : connected.filter(v => v.id.length === 24));
  const keys = $derived(page === 'API Keys');
  const shared = $derived(page === 'Stores');
  const storeNames = $derived(new Map(access.stores.map(s => [s.id, s.name])));
  const names = $derived(new Map(devices.map(d => [d.id, d.name])));
  let search = $state('');
  const query = $derived(search.trim().toLowerCase());
  const rows = $derived<(ApiKey | Device | Store)[]>(keys ? access.keys : shared ? access.stores : devices);
  function describe(row: ApiKey | Device | Store) {
    if ('devices' in row) return [
      ...row.devices.map(id => names.get(id) ?? 'Unavailable'),
      ...typeof row.stores === 'string' ? [row.stores === 'write' ? 'All stores (read, write and create)' : 'All stores (read)'] : Object.entries(row.stores).map(([id, level]) => (storeNames.get(id) ?? 'Unavailable') + ' (' + level + ')')
    ].join(', ') || 'No access';
    return shared ? row.id : 'browser' in row ? row.browser ?? '' : '';
  }
  function labels(row: ApiKey | Device | Store) {
    return 'tags' in row ? row.tags ?? [] : [];
  }
  const matches = $derived(rows.filter(row => [row.name, describe(row), ...labels(row)].some(value => value.toLowerCase().includes(query))));

  let drafts = $state<Record<string, string>>({});
  let busy = $state(false);
  let error = $state('');
  let notice = $state('');
  let menu: HTMLDivElement;
  let adding = $state<AddDevice>()!;
  let dialog = $state<HTMLDialogElement>()!;
  let target = $state<Item>();
  let action = $state('');
  const removing = $derived(action === 'Delete' || action === 'Revoke');
  let name = $state('');
  let tags = $state<string[]>([]);
  let draft = $state('');
  const suggestions = $derived([...new Set(devices.flatMap(labels))].sort());
  let assigned = $state<string[]>([]);
  let scope = $state('none');
  let granted = $state<Record<string, string>>({});
  const stores = $derived(scope === 'read' || scope === 'write' ? scope
    : scope === 'selected' ? Object.fromEntries(Object.entries(granted).filter(([, level]) => level)) : {});
  let expiration = $state('');
  let lifetime = $state('never');
  let secret = $state('');
  let copied = $state(false);
  let now = $state(Date.now());

  $effect(() => {
    const timer = setInterval(() => now = Date.now(), 30000);
    return () => clearInterval(timer);
  });

  function stamp(date: string) {
    return new Date(date).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
  }

  async function request(path: string, method: string, body?: object) {
    if (busy) return;
    busy = true;
    error = '';
    try {
      const response = await fetch('/' + path, {
        method, redirect: 'error', headers: { 'X-API-Key': apiKey, 'Content-Type': 'application/json' },
        body: body && JSON.stringify(body)
      });
      const result = await response.json();
      if (!response.ok) throw Error(typeof result.detail === 'string' ? result.detail : 'Check the entered details.');
      return result;
    } catch (e) {
      error = e instanceof Error ? e.message : 'Could not save changes.';
    } finally {
      busy = false;
    }
  }

  async function options(item: Item, button: HTMLButtonElement) {
    target = item;
    const rect = button.getBoundingClientRect();
    menu.showPopover();
    await tick();
    menu.style.left = Math.max(6, rect.right - menu.offsetWidth) + 'px';
    menu.style.top = (rect.bottom + menu.offsetHeight + 5 < innerHeight ? rect.bottom + 3 : rect.top - menu.offsetHeight - 3) + 'px';
    menu.querySelector('button')?.focus();
  }

  const device = $derived(!keys && !shared ? access.paired.find(d => d.id === target?.id) : undefined);
  const picture = $derived(access.paired.find(d => d.id === target?.id && d.image));

  async function reopen() {
    if (!picture) return;
    menu.hidePopover();
    if (!picture.cast) return open('New link', picture);
    notice = 'Opening Portal on ' + picture.name + '…';
    const result = await request('admin/screens/' + picture.id + '/show', 'POST');
    notice = result ? 'Portal is showing on ' + picture.name + '.' : '';
  }

  function open(title: string, item?: Item) {
    menu.hidePopover();
    action = title;
    error = secret = '';
    copied = false;
    target = item;
    name = item?.name ?? '';
    tags = item ? [...labels(item as Device)] : [];
    draft = '';
    const key = access.keys.find(k => k.id === item?.id);
    assigned = key?.devices.slice() ?? [];
    granted = typeof key?.stores === 'object' ? { ...key.stores } : {};
    scope = typeof key?.stores === 'string' ? key.stores : Object.keys(granted).length ? 'selected' : 'none';
    expiration = '';
    lifetime = key?.expires_at ? 'custom' : 'never';
    if (key?.expires_at) {
      const date = new Date(key.expires_at);
      expiration = new Date(+date - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
    }
    dialog.showModal();
    void tick().then(() => dialog.querySelector('input')?.select());
  }

  async function submit() {
    if (busy) return;
    const path = shared && !target ? 'stores' : 'admin/' + (keys ? 'keys' : shared ? 'stores' : 'devices') + (target ? '/' + target.id : '');
    if (action === 'New link' && target) {
      const result = await request('admin/screens/' + target.id + '/link', 'POST');
      if (result) {
        dialog.close();
        adding.showLink(name, result.url);
      }
      return;
    }
    if (action.endsWith(' key') && !keys && target) {
      const removing = action === 'Remove key';
      const result = await request('admin/devices/' + target.id + '/key', removing ? 'DELETE' : 'POST');
      if (result) {
        dialog.close();
        if (!removing) adding.showKey(name, result.key);
      }
      return;
    }
    // Keep a tag that was typed but not entered.
    const labeled = [...new Set([...tags, draft.trim().toLowerCase()])].filter(Boolean);
    if (action === 'Edit device' && labeled.length > 16) {
      error = 'A device can have up to 16 tags.';
      return;
    }
    const remove = removing;
    const expiry = lifetime === 'custom' ? new Date(expiration) : lifetime === 'never' ? null : new Date(Date.now() + Number(lifetime) * 86400000);
    const result = await request(path, remove ? 'DELETE' : target ? 'PATCH' : 'POST', remove ? undefined : {
      name: name.trim(),
      ...(action === 'Edit device' && { tags: labeled }),
      ...(keys && { devices: assigned, stores, expires_at: expiry?.toISOString() ?? null })
    });
    if (result?.key) {
      secret = result.key;
      action = 'API key created';
    } else if (result) dialog.close();
  }

  async function copy() {
    try { await navigator.clipboard.writeText(secret); copied = true; }
    catch { dialog.querySelector('input')?.select(); error = 'Select and copy the key manually.'; }
  }
</script>

<section class="@container flex min-h-0 flex-1 flex-col overflow-y-auto px-3 pb-8 md:px-1.5">
  <div class="sticky top-0 z-10 flex h-10 shrink-0 items-center gap-1 bg-white pb-2 md:mx-2 md:h-9 md:pb-1 dark:bg-base-900">
    <label class="flex h-full min-w-0 flex-1 items-center gap-2 text-base-400 dark:text-base-500">
      <span class="glyph mask-[url(iconoir/icons/search.svg)]"></span>
      <input type="search" bind:value={search} placeholder="Search" aria-label={'Search ' + page}
        class="min-w-0 flex-1 bg-transparent text-[13px] text-base-800 outline-hidden placeholder:text-base-400 dark:text-base-100 dark:placeholder:text-base-500" />
    </label>
    {#if search}
      <button class="icon" aria-label="Clear filter" onclick={() => search = ''}>
        <span class="glyph mask-[url(iconoir/icons/xmark.svg)]"></span>
      </button>
    {/if}
    {#if keys || shared}
      <button class="toolbar-action" onclick={() => open(keys ? 'Create key' : 'Create store')}>
        <span aria-hidden="true" class="glyph size-3 mask-[url(iconoir/icons/plus.svg)]"></span>{keys ? 'Create key' : 'Create store'}
      </button>
    {:else if access.required}
      <button class="toolbar-action" onclick={() => adding.open()}>
        <span aria-hidden="true" class="glyph size-3 mask-[url(iconoir/icons/plus.svg)]"></span>Add device
      </button>
    {/if}
  </div>
  {#if notice}<p role="status" class="my-2 text-xs md:mx-2">{notice}</p>{/if}
  {#if error && !dialog?.open}<p role="alert" class="my-2 text-xs md:mx-2">{error}</p>{/if}
  {#if page === 'Devices' && access.pending.length}
    <section aria-labelledby="requests-heading" class="mb-4 px-2">
      <h2 id="requests-heading" class="py-1.5 text-xs uppercase text-base-900 dark:text-base-100">Pairing requests</h2>
      {#each access.pending as item (item.id)}
        <form class="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-2 py-2 @lg:grid-cols-[1fr_auto_auto]" onsubmit={e => {
          e.preventDefault();
          void request('admin/devices', 'POST', { id: item.id, name: (drafts[item.id] ?? item.name).trim() });
        }}>
          <div class="flex min-w-0 items-center gap-2">
            <span class="grid size-6 shrink-0 place-items-center rounded-full bg-base-100/60 dark:bg-base-850">
              <span class="glyph mask-[url(iconoir/icons/window-check.svg)]"></span>
            </span>
            <div class="min-w-0 flex-1">
              <label class="group -ms-1 flex h-6 w-fit max-w-full cursor-text items-center gap-1 rounded-md px-1 transition-colors hover:bg-base-50 focus-within:bg-base-50 dark:hover:bg-base-850 dark:focus-within:bg-base-850">
                <input class="min-w-0 truncate bg-transparent text-xs text-base-900 outline-hidden [field-sizing:content] dark:text-white" aria-label="Device name"
                  required maxlength="64" placeholder="Device name" autocomplete="off" onfocus={e => e.currentTarget.select()}
                  value={drafts[item.id] ?? item.name} oninput={e => drafts[item.id] = e.currentTarget.value} />
                <span class="glyph size-3 text-base-500 mask-[url(iconoir/icons/edit-pencil.svg)] group-focus-within:hidden"></span>
              </label>
              <div class="truncate text-[11px] leading-4 text-base-600 dark:text-base-400" title={item.browser + ' · ' + item.ip}>{item.browser} · {item.ip}</div>
            </div>
          </div>
          <span class="whitespace-nowrap text-xs font-medium tracking-widest text-base-900 tabular-nums dark:text-white">{item.code.slice(0,3)} {item.code.slice(3)}</span>
          <div class="col-span-2 flex items-center justify-end gap-1 @lg:col-span-1">
            <button type="button" class="secondary" disabled={busy} onclick={() => request('admin/pairings/' + item.id, 'DELETE')}>Deny</button>
            <button class="primary" disabled={busy || !(drafts[item.id] ?? item.name).trim()}>Approve</button>
          </div>
          {#if item.previous}<p class="col-span-full ps-8 text-[11px] text-base-600 dark:text-base-400">Approving this browser restores its saved screens.</p>{/if}
        </form>
      {/each}
    </section>
  {/if}

  {#if matches.length}
    <table aria-label={page} class="w-full table-fixed text-start text-xs text-base-600 dark:text-base-400">
      <thead class="text-start text-base-800 uppercase dark:text-base-200">
        <tr>
          <th scope="col">Name</th>
          <th scope="col" class="hidden @lg:table-cell">{keys ? 'Access' : shared ? 'ID' : 'Type'}</th>
          {#if suggestions.length && !keys && !shared}<th scope="col" class="hidden @2xl:table-cell">Tags</th>{/if}
          <th scope="col" class={['hidden @2xl:table-cell', !keys && !shared && 'w-24']}>{keys || shared ? 'Created' : 'Last seen'}</th>
          <th scope="col" class="w-26 @lg:w-32">{keys ? 'Expires' : shared ? 'API keys' : 'Status'}</th>
          <th scope="col" class="w-9 pointer-coarse:w-12"><span class="sr-only">Actions</span></th>
        </tr>
      </thead>
      <tbody>
        {#each matches as row (row.id)}
          {const details = $derived(describe(row))}
          {const tagged = $derived(labels(row))}
          <tr class="hover:bg-base-50 focus-within:bg-base-50 dark:hover:bg-base-850/50 dark:focus-within:bg-base-850/50">
            <td>
              <button aria-label={row.name} aria-describedby={'details-' + row.id} class="flex w-full items-center gap-2 text-start hover:underline"
                onclick={() => keys ? open('Edit key', row) : view(row.id)}>
                <span class="grid size-6 shrink-0 place-items-center rounded-full bg-base-100/60 dark:bg-base-850">
                  {#if keys}<span class="glyph mask-[url(iconoir/icons/key.svg)]"></span>
                  {:else if shared}<span class="glyph mask-[url(iconoir/icons/database.svg)]"></span>
                  {:else}<span class={['glyph', 'screen' in row && row.screen === false ? 'mask-[url(iconoir/icons/cpu.svg)]' : 'mask-[url(iconoir/icons/web-window.svg)]']}></span>{/if}
                </span>
                <span class="min-w-0">
                  <span class="block truncate text-base-900 dark:text-white" title={row.name}>{row.name}</span>
                  <span id={'details-' + row.id} class="block truncate @lg:hidden">{details}</span>
                  {#if tagged.length}<span class="mt-0.5 flex flex-wrap gap-1 @2xl:hidden"><Tags tags={tagged} readonly /></span>{/if}
                </span>
              </button>
            </td>
            <td class="hidden truncate @lg:table-cell" title={details}>{details || '—'}</td>
            {#if suggestions.length && !keys && !shared}
              <td class="hidden @2xl:table-cell"><span class="flex flex-wrap gap-1"><Tags tags={tagged} readonly /></span></td>
            {/if}
            {#if 'devices' in row}
              <td class="hidden truncate @2xl:table-cell">{stamp(row.created_at)}</td>
              <td>{row.expires_at ? (+new Date(row.expires_at) <= now ? 'Expired' : stamp(row.expires_at)) : 'Never'}</td>
            {:else if 'created_at' in row}
              <td class="hidden truncate @2xl:table-cell">{stamp(row.created_at)}</td>
              <td>{access.keys.filter(k => typeof k.stores === 'string' || row.id in k.stores).length || 'None'}</td>
            {:else}
              <td class="hidden truncate @2xl:table-cell">
                {#if row.online && row.screen !== false}Now
                {:else if row.screen === false && row.last_seen === row.paired_at}Never
                {:else if row.last_seen}
                  <time datetime={row.last_seen} title={new Date(row.last_seen).toLocaleString()}>{ago(row.last_seen, now)}</time>
                {:else}—{/if}
              </td>
              <td>
                <span class="flex items-center gap-1.5">
                  {#if row.screen === false}
                    {const used = $derived(row.last_seen !== row.paired_at)}
                    {const recent = $derived(used && !!row.last_seen && now - Date.parse(row.last_seen) < 120000)}
                    <span class={['size-1.5 rounded-full', recent ? 'bg-emerald-500' : 'bg-base-400']}></span>
                    {!used ? 'Not used yet' : recent ? 'Active' : 'Idle'}
                  {:else}
                    <span class={['size-1.5 rounded-full', row.online ? 'bg-emerald-500' : 'bg-base-400']}></span>
                    {row.online ? 'Online' : 'Offline'}
                  {/if}
                </span>
              </td>
            {/if}
            <td>
              <button class="icon pointer-coarse:size-9" aria-label={'Options for ' + row.name} aria-haspopup="menu"
                onclick={e => options(row, e.currentTarget)}>
                <span class="glyph mask-[url(iconoir/icons/more-horiz.svg)]"></span>
              </button>
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
  {:else if query}
    <div class="empty"><h2>No results</h2><button class="secondary" onclick={() => search = ''}>Clear search</button></div>
  {:else if keys}
    <div class="empty">
      <span class="glyph mask-[url(iconoir/icons/key.svg)]"></span>
      <h2>No API keys yet</h2>
      <p>Create a key to give an agent access to selected devices and stores.</p>
    </div>
  {:else if shared}
    <div class="empty">
      <h2>No stores yet</h2>
      <p>Create a store for data your agents and screens share.</p>
    </div>
  {:else if !access.pending.length}
    <div class="empty">
      <span class="glyph size-3.5! mask-[url(iconoir/icons/web-window.svg)]"></span>
      <h2>{access.required ? 'No devices yet' : 'No devices connected'}</h2>
      {#if access.required}
        <button class="hover:underline" onclick={() => adding.open()}>Add a device</button>
      {:else}
        <a href="/" target="_blank" rel="noopener" class="flex items-center gap-1 hover:underline">Open Portal to connect a device<span class="glyph mask-[url(iconoir/icons/arrow-up-right.svg)]"></span></a>
      {/if}
    </div>
  {/if}
</section>

<div bind:this={menu} role="menu" popover="auto" aria-label="Options"
  class="popover">
  {#if target}
    {#if !keys}
      <button role="menuitem" class="option" onclick={() => target && view(target.id)}>
        <span class="glyph mask-[url(iconoir/icons/eye.svg)]"></span>{shared ? 'View items' : device?.screen === false ? 'View state' : 'View screen'}
      </button>
    {/if}
    {#if picture}
      <button role="menuitem" class="option" disabled={busy} onclick={reopen}>
        <span class={['glyph', picture.cast ? 'mask-[url(iconoir/icons/chromecast.svg)]' : 'mask-[url(iconoir/icons/link.svg)]']}></span>{picture.cast ? 'Show Portal' : 'New link'}
      </button>
    {/if}
    {#if device}
      <button role="menuitem" class="option" onclick={() => open(device.key ? 'New key' : 'Add key', device)}>
        <span class="glyph mask-[url(iconoir/icons/key.svg)]"></span>{device.key ? 'New key' : 'Add key'}
      </button>
      {#if device.key && device.screen}
        <button role="menuitem" class="option" onclick={() => open('Remove key', device)}>
          <span class="glyph mask-[url(iconoir/icons/xmark.svg)]"></span>Remove key
        </button>
      {/if}
    {/if}
    {#if keys || shared || access.required}
      <button role="menuitem" class="option" onclick={() => open(keys ? 'Edit key' : shared ? 'Rename store' : 'Edit device', target)}>
        <span class="glyph mask-[url(iconoir/icons/edit-pencil.svg)]"></span>{shared ? 'Rename' : 'Edit'}
      </button>
      <button role="menuitem" class="option" onclick={() => open(keys ? 'Revoke' : 'Delete', target)}>
        <span class="glyph mask-[url(iconoir/icons/trash.svg)]"></span>{keys ? 'Revoke' : 'Delete'}
      </button>
    {/if}
  {/if}
</div>

<dialog bind:this={dialog} aria-labelledby="access-title" oncancel={e => { if (busy) e.preventDefault(); }}
  onclose={() => { if (!dialog.open) secret = error = action = ''; }} class={['panel', removing && 'confirm']}>
  <form onsubmit={e => { e.preventDefault(); if (secret) dialog.close(); else void submit(); }}>
    {#if removing}
      <h2 id="access-title">{action} {keys ? 'key' : shared ? 'store' : 'device'}?</h2>
    {:else}
      <div class="mb-2 flex items-center justify-between">
        <h2 class="text-xs text-base-600 dark:text-base-400" id="access-title">{action}</h2>
        <button type="button" class="icon" aria-label="Close" disabled={busy} onclick={() => dialog.close()}>
          <span class="glyph size-4 mask-[url(iconoir/icons/xmark.svg)]"></span>
        </button>
      </div>
    {/if}
    {#if secret}
      <p class="mb-2 text-xs">Copy this key now. It won’t be shown again.</p>
      <div class="flex items-center gap-1">
        <input readonly aria-label="New API key" class="field min-w-0 flex-1 font-mono" value={secret} onclick={e => e.currentTarget.select()} />
        <button type="button" aria-label={copied ? 'Copied' : 'Copy key'} class="icon" onclick={copy}>
          {#if copied}<span class="glyph mask-[url(iconoir/icons/check.svg)]"></span>
          {:else}<span class="glyph mask-[url(iconoir/icons/copy.svg)]"></span>{/if}
        </button>
      </div>
    {:else if removing}
      <p>{action} “{name}”? {keys ? 'Agents using this key will lose access immediately.' : shared ? 'This permanently deletes every document in this store. Screens and agents using it will lose access immediately.' : 'This will disconnect the device and permanently delete its screens and data.'}</p>
    {:else if action.endsWith(' key') && !keys}
      <p class="break-words">{#if action === 'Add key'}Create a key for <strong class="font-medium">{name}</strong>? A board or script with it can read and change this device’s state, and nothing else.
        {:else if action === 'New key'}Create a new key for <strong class="font-medium">{name}</strong>? The current key stops working, so you’ll need to update the board or script.
        {:else}Remove the key from <strong class="font-medium">{name}</strong>? Boards and scripts using it will lose access immediately.{/if}</p>
    {:else if action === 'New link'}
      <p class="break-words">Create a new link for <strong class="font-medium">{name}</strong>? The current link stops working, so you’ll need to update the device.</p>
    {:else if action}
      <input class="block h-7 w-full bg-transparent text-sm font-medium outline-hidden placeholder:text-base-400 dark:placeholder:text-base-600"
        aria-label={keys ? 'Name' : shared ? 'Store name' : 'Device name'} placeholder={keys ? 'Key name' : shared ? 'Store name' : 'Device name'}
        maxlength="64" required bind:value={name} autocomplete="off" />
      {#if action === 'Edit device'}
        <div class="mt-2"><Tags bind:tags bind:draft {suggestions} /></div>
        <p class="mt-3 text-xs text-base-600 dark:text-base-400">Agents can send to every device with the same tag.</p>
      {/if}
      {#if keys}
        <fieldset class="mt-4 text-xs">
          <legend class="mb-1 text-base-600 dark:text-base-400">Devices</legend>
          <div class="-mx-2 max-h-48 overflow-y-auto px-2">
            {#each devices as device (device.id)}
              <label class="setting-row relative cursor-pointer has-focus-visible:bg-base-50 dark:has-focus-visible:bg-base-850">
                <input type="checkbox" class="peer absolute inset-0 size-full cursor-pointer opacity-0" bind:group={assigned} value={device.id} />
                <span class="glyph mask-[url(iconoir/icons/web-window.svg)]"></span>
                <span class="min-w-0 flex-1 truncate">{device.name}</span>
                {#if !device.online && device.screen !== false}<span class="text-[11px] text-base-500">Offline</span>{/if}
                <span class="glyph size-4 opacity-0 mask-[url(iconoir/icons/check.svg)] peer-checked:opacity-100"></span>
              </label>
            {:else}
              <p class="text-base-500">No devices yet.</p>
            {/each}
          </div>
        </fieldset>
        <label class="setting-row relative mt-3 cursor-pointer">
          <span class="glyph mask-[url(iconoir/icons/database.svg)]"></span>
          <span class="flex-1">Stores</span>
          <select class="h-7 cursor-pointer appearance-none bg-transparent pe-5 text-end text-base-600 dark:text-base-400 dark:scheme-dark" bind:value={scope}>
            <option value="none">No access</option>
            <option value="read">Read all</option>
            <option value="write">Read, write and create</option>
            <option value="selected">Selected stores</option>
          </select>
          <span class="glyph pointer-events-none absolute end-2 mask-[url(iconoir/icons/nav-arrow-down.svg)]"></span>
        </label>
        {#if scope === 'selected'}
          <div class="-mx-2 max-h-48 overflow-y-auto px-2 ps-8 text-xs">
            {#each access.stores as store (store.id)}
              <label class="setting-row relative cursor-pointer">
                <span class="min-w-0 flex-1 truncate">{store.name}</span>
                <select class="h-7 cursor-pointer appearance-none bg-transparent pe-5 text-end text-base-600 dark:text-base-400 dark:scheme-dark"
                  value={granted[store.id] ?? ''} onchange={e => granted[store.id] = e.currentTarget.value}>
                  <option value="">No access</option>
                  <option value="read">Read</option>
                  <option value="write">Read and write</option>
                </select>
                <span class="glyph pointer-events-none absolute end-2 mask-[url(iconoir/icons/nav-arrow-down.svg)]"></span>
              </label>
            {:else}
              <p class="px-2 text-base-500">No stores yet.</p>
            {/each}
          </div>
        {/if}
        <label class="setting-row relative cursor-pointer">
          <span class="glyph mask-[url(iconoir/icons/clock.svg)]"></span>
          <span class="flex-1">Expiration</span>
          <select class="h-7 cursor-pointer appearance-none bg-transparent pe-5 text-end text-base-600 dark:text-base-400 dark:scheme-dark" bind:value={lifetime}>
            <option value="never">Never</option>
            <option value="7">7 days</option>
            <option value="30">30 days</option>
            <option value="90">90 days</option>
            <option value="custom">Custom</option>
          </select>
          <span class="glyph pointer-events-none absolute end-2 mask-[url(iconoir/icons/nav-arrow-down.svg)]"></span>
        </label>
        {#if lifetime === 'custom'}
          <input required aria-label="Expiration date" class="field mt-1 w-full dark:scheme-dark" type="datetime-local" bind:value={expiration} />
        {/if}
      {/if}
    {/if}
    {#if error}<p role="alert" class="mt-3 text-xs">{error}</p>{/if}
    <div class={removing ? 'actions' : 'mt-4 flex justify-end gap-1.5'}>
      {#if !secret}<button type="button" class="secondary" disabled={busy} onclick={() => dialog.close()}>Cancel</button>{/if}
      <button class="primary" disabled={busy || (!secret && (!name.trim() || (!target && keys && !assigned.length && !Object.keys(stores).length)))}>
        {secret ? 'Done' : action.startsWith('Create') || action === 'New link' || (!keys && (action === 'New key' || action === 'Add key')) ? 'Create' : action.startsWith('Edit') || action.startsWith('Rename') ? 'Save' : action}
      </button>
    </div>
  </form>
</dialog>

{#if page === 'Devices'}<AddDevice bind:this={adding} {apiKey} pending={access.pending.length} />{/if}

<style>
  th, td { padding: .375rem .5rem; text-align: start; font-weight: 400 }
  td:first-child { border-radius: .75rem 0 0 .75rem }
  td:last-child { border-radius: 0 .75rem .75rem 0; padding-inline: .375rem }
</style>
