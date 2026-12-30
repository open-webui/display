<script lang="ts">
  import type { Snippet } from 'svelte';
  import { quintOut } from 'svelte/easing';
  import { prefersReducedMotion } from 'svelte/motion';
  import { slide } from 'svelte/transition';

  let { id, name, online = false, forceOpen = false, addLabel, add, drop, children }: {
    id: string; name: string; online?: boolean; forceOpen?: boolean; addLabel: string; add: () => void; drop?: () => void; children: Snippet;
  } = $props();

  // svelte-ignore state_referenced_locally
  const storage = 'portal.section.' + id;
  let expanded = $state(stored());
  let over = $state(false);
  const open = $derived(forceOpen || expanded);

  function stored() {
    try { return localStorage.getItem(storage) !== 'false'; } catch { return true; }
  }

  function toggle() {
    if (forceOpen) return;
    expanded = !expanded;
    try { localStorage.setItem(storage, String(expanded)); } catch {}
  }
</script>

<section aria-labelledby={'section-' + id}
  class="relative mb-2"
  ondragover={e => {
    if (!drop) return;
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
    over = true;
  }}
  ondragleave={e => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) over = false; }}
  ondrop={e => {
    over = false;
    if (!drop) return;
    e.preventDefault();
    drop();
  }}>
  {#if drop && over}
    <div class="pointer-events-none absolute inset-0 z-10 bg-black/[.02] ring-1 ring-black/10 ring-inset dark:bg-white/[.02] dark:ring-white/10"></div>
  {/if}
  <div class="flex h-7 items-center gap-1 ps-3 pe-1 md:ps-2">
    <h2 class="flex h-full min-w-0 flex-1">
      <button id={'section-' + id} aria-expanded={open} aria-controls={'screens-' + id} onclick={toggle}
        class="group/heading flex h-full min-w-0 flex-1 items-center gap-1 text-start text-xs text-base-600 transition-colors hover:text-base-900 dark:text-base-400 dark:hover:text-white">
        <span class="truncate" dir="auto" title={name}>{name}</span>
        {#if online}
          <span class="ms-0.5 size-1.5 shrink-0 rounded-full bg-emerald-500" title="Online"><span class="sr-only">Online</span></span>
        {/if}
        <span aria-hidden="true" class={['glyph size-3 shrink-0 opacity-0 transition mask-[url(iconoir/icons/nav-arrow-right.svg)] group-hover/heading:opacity-100 group-focus-visible/heading:opacity-100 pointer-coarse:opacity-100',
          open && 'rotate-90']}></span>
      </button>
    </h2>
    <button aria-label={addLabel} title={addLabel} onclick={add}
      class="grid size-7 shrink-0 place-items-center rounded-lg text-base-400 transition-colors hover:text-base-700 focus-visible:text-base-700 dark:text-base-600 dark:hover:text-base-300 dark:focus-visible:text-base-300">
      <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/plus.svg)]"></span>
    </button>
  </div>
  <div id={'screens-' + id}>
    {#if open}
      <div transition:slide={{ duration: prefersReducedMotion.current ? 0 : 300, easing: quintOut }}>
        {@render children()}
      </div>
    {/if}
  </div>
</section>
