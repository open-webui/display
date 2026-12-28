<script lang="ts">
  import { onMount } from 'svelte';
  import Preview from './Preview.svelte';

  let { apiKey, scope, id, title, close, saved }: {
    apiKey: string; scope: string; id?: number; title: string; close: () => void; saved: (id: number) => void;
  } = $props();

  let dialog: HTMLDialogElement;
  let draft = $state('');
  let original = $state('');
  let duration = $state<number | null>(null);
  let preview = $state(false);
  let saving = $state(false);
  let error = $state('');
  const changed = $derived(draft !== original && !!draft.trim());

  onMount(() => {
    dialog.showModal();
    if (!id) return;
    const controller = new AbortController();
    fetch('/portal/history/' + id + scope, { headers: { 'X-API-Key': apiKey }, signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw Error();
        const page = await response.json();
        original = draft = page.content;
        duration = page.duration;
      }).catch(() => error = 'Could not load this version.');
    return () => controller.abort();
  });

  async function save() {
    if (!changed || saving) return;
    saving = true;
    try {
      const response = await fetch('/portal/history' + scope, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-API-Key': apiKey },
        body: JSON.stringify({ content: draft, title: title || null, duration })
      });
      if (response.ok) {
        saved((await response.json()).id);
        return;
      }
      error = response.status === 413 ? 'HTML exceeds the server size limit.' :
        response.status === 409 ? 'No room in history for another version.' : 'Could not save this version.';
    } catch {
      error = 'Could not save this version.';
    }
    saving = false;
  }
</script>

<dialog bind:this={dialog} aria-label="Edit HTML" oncancel={event => { if (saving) event.preventDefault(); }} onclose={close}
  class="m-auto w-[56rem] max-w-[calc(100vw-1rem)] rounded-2xl border border-base-100 bg-white text-base-900 shadow-xl backdrop:bg-black/50 dark:border-base-850 dark:bg-base-900 dark:text-base-100">
  <div class="flex h-[min(80dvh,46rem)] flex-col px-4 pt-3 pb-4">
    <header class="mb-2 flex items-center gap-2">
      <h2 class="shrink-0 text-sm font-medium">{id ? 'Edit HTML' : 'New screen'}</h2>
      <span class="truncate text-xs text-base-500">{title}</span>
    </header>
    <div class="min-h-0 flex-1 overflow-auto rounded-2xl border border-base-100/80 bg-base-50/60 dark:border-base-850 dark:bg-base-950/40">
      <textarea class="size-full resize-none p-3 font-mono text-xs leading-5 outline-none" hidden={preview} aria-label="HTML"
        spellcheck="false" autocapitalize="off" autocomplete="off" wrap="off" disabled={(!!id && !original) || saving} bind:value={draft}
        onkeydown={e => { if ((e.metaKey || e.ctrlKey) && e.key === 's') { e.preventDefault(); void save(); } }}></textarea>
      {#if preview}
        <div class="grid h-full items-center"><Preview {apiKey} id={id ?? 0} {draft} /></div>
      {/if}
    </div>
    {#if error}<p class="mt-2 text-xs" role="alert">{error}</p>{/if}
    <footer class="mt-3 flex items-center gap-3 text-xs">
      <button class="mr-auto text-base-600 hover:underline dark:text-base-400" disabled={!draft.trim()} onclick={() => preview = !preview}>
        {preview ? 'HTML' : 'Preview'}
      </button>
      <button class="text-base-600 hover:underline dark:text-base-400" disabled={saving} onclick={close}>Cancel</button>
      <button class="h-7 rounded-lg bg-base-900 px-2.5 text-white hover:bg-black dark:bg-base-100 dark:text-base-900 dark:hover:bg-white"
        disabled={!changed || saving} onclick={save}>{saving ? 'Saving…' : id ? 'Save new version' : 'Save'}</button>
    </footer>
  </div>
</dialog>
