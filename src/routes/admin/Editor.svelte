<script lang="ts">
  import { onMount } from 'svelte';
  import Preview from './Preview.svelte';

  let { apiKey, scope, state: live, stores, id, title, close, saved }: {
    apiKey: string; scope: string; state: string; stores: Record<string, { id: string; rev: string }>; id?: number; title: string; close: () => void; saved: (id: number) => void;
  } = $props();

  // Load CodeMirror only when editing.
  const editor = import('./CodeEditor.svelte');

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
  class="panel w-[56rem]">
  <div class="flex h-[min(80dvh,46rem)] flex-col">
    <header class="mb-3 flex items-center gap-2">
      <h2 class="min-w-0 flex-1 truncate text-[13px]" title={title}>{id ? title || 'Edit HTML' : 'New screen'}</h2>
      <div class="flex items-center gap-px rounded-lg bg-base-50 p-0.5 dark:bg-base-950">
        <button class="mode" aria-pressed={!preview} onclick={() => preview = false}>
          <span class="glyph mask-[url(iconoir/icons/code.svg)]"></span>HTML
        </button>
        <button class="mode" aria-pressed={preview} disabled={!draft.trim()} onclick={() => preview = true}>
          <span class="glyph mask-[url(iconoir/icons/eye.svg)]"></span>Preview
        </button>
      </div>
      <button class="icon" aria-label="Close editor" disabled={saving} onclick={close}>
        <span class="glyph size-4 mask-[url(iconoir/icons/xmark.svg)]"></span>
      </button>
    </header>
    <div class="min-h-0 flex-1 overflow-hidden rounded-2xl border border-base-100/80 bg-base-50/60 dark:border-base-850 dark:bg-base-950/40">
      <div class="h-full py-1" hidden={preview}>
        {#if !id || original}
          {#await editor then { default: CodeEditor }}
            <CodeEditor bind:value={draft} language="html" label="HTML" placeholder="Enter HTML…" readonly={saving} autofocus {save} />
          {:catch}
            <p role="alert" class="p-3 text-xs">Could not load the editor. Reload the page.</p>
          {/await}
        {/if}
      </div>
      {#if preview}
        <div class="grid h-full items-center overflow-auto"><Preview {apiKey} id={id ?? 0} {scope} state={live} {stores} {draft} /></div>
      {/if}
    </div>
    {#if error}<p class="mt-2 text-xs" role="alert">{error}</p>{/if}
    <footer class="mt-3 flex items-center justify-end gap-1.5 text-xs">
      <button class="secondary" disabled={saving} onclick={close}>Cancel</button>
      <button class="primary"
        disabled={!changed || saving} onclick={save}>{saving ? 'Saving…' : id ? 'Save new version' : 'Save'}</button>
    </footer>
  </div>
</dialog>
