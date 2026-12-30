<script lang="ts">
  // Matches the tags in Open WebUI (src/lib/components/common/Tags.svelte).
  import { tick } from 'svelte';

  let { tags = $bindable([]), draft = $bindable(''), suggestions = [], readonly = false }: {
    tags?: string[]; draft?: string; suggestions?: string[]; readonly?: boolean;
  } = $props();

  const id = $props.id();
  let container = $state<HTMLDivElement>();
  let input = $state<HTMLInputElement>();
  let popup = $state<HTMLDivElement>();
  let open = $state(false);
  let index = $state(-1);
  const options = $derived(suggestions.filter(tag => !tags.includes(tag) && tag.includes(draft.trim().toLowerCase())));
  const expanded = $derived(open && options.length > 0);
  const chip = 'flex max-w-full min-w-0 items-center gap-1 rounded-full border border-base-100 bg-base-100/50 px-1.5 py-[0.0625rem] text-xs text-base-600 dark:border-base-800 dark:bg-base-800/50 dark:text-base-300';

  // The dialog is in the top layer, so the list has to be there too.
  $effect(() => {
    if (!popup || !container || !input) return;
    if (!expanded) return popup.hidePopover();
    void tags.length;
    const box = container.getBoundingClientRect();
    popup.style.width = box.width + 'px';
    popup.style.left = box.left + 'px';
    popup.style.top = input.getBoundingClientRect().bottom + 4 + 'px';
    popup.showPopover();
  });

  function add(value = draft) {
    const tag = value.trim().toLowerCase();
    if (tag && !tags.includes(tag)) tags = [...tags, tag];
    draft = '';
    index = -1;
    open = false;
  }

  async function remove(tag: string) {
    tags = tags.filter(item => item !== tag);
    await tick();
    input?.focus();
    open = false;
  }

  function keydown(event: KeyboardEvent) {
    if (event.isComposing) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      if (!options.length) return;
      event.preventDefault();
      open = true;
      index = Math.max(0, Math.min(options.length - 1, index + (event.key === 'ArrowDown' ? 1 : -1)));
      void tick().then(() => document.getElementById(id + index)?.scrollIntoView({ block: 'nearest' }));
    } else if (event.key === ',' || event.key === 'Enter' && (draft.trim() || expanded && options[index])) {
      event.preventDefault();
      add(event.key === 'Enter' && expanded && options[index] ? options[index] : draft);
    } else if (event.key === 'Backspace' && !draft && tags.length) {
      tags = tags.slice(0, -1);
    } else if (event.key === 'Escape' && expanded) {
      event.preventDefault();
      open = false;
    }
  }
</script>

{#if readonly}
  {#each tags as tag (tag)}<span class={chip} title={tag}><span class="truncate">{tag}</span></span>{/each}
{:else}
  <div bind:this={container} class="flex w-full flex-wrap items-center gap-1">
    {#each tags as tag (tag)}
      <button type="button" aria-label={'Remove ' + tag} class={[chip, 'transition-colors hover:bg-base-100 dark:hover:bg-base-800']} onclick={() => remove(tag)}>
        <span class="truncate">{tag}</span>
        <span class="glyph size-3 mask-[url(iconoir/icons/xmark.svg)]"></span>
      </button>
    {/each}
    <input bind:this={input} bind:value={draft} maxlength="32" autocomplete="off" autocapitalize="none"
      class={['min-w-24 flex-1 bg-transparent text-xs outline-hidden placeholder:text-base-400 dark:placeholder:text-base-600', tags.length && 'px-0.5']}
      placeholder="Add a tag..." aria-label="Add a tag" role="combobox" aria-autocomplete="list" aria-controls={id} aria-expanded={expanded}
      aria-activedescendant={expanded && options[index] ? id + index : undefined}
      onfocus={() => { open = true; index = -1; }} oninput={() => { open = true; index = -1; }} onblur={() => open = false} onkeydown={keydown} />
    <div bind:this={popup} {id} popover="manual" role="listbox" aria-label="Tags"
      class="fixed inset-auto m-0 max-h-48 min-w-48 overflow-y-auto rounded-2xl border border-base-200 bg-white p-0.5 shadow-lg dark:border-base-800 dark:bg-base-850">
      {#each options as tag, i (tag)}
        <button type="button" id={id + i} role="option" aria-selected={index === i} tabindex="-1"
          class={['flex w-full items-center rounded-xl px-2 py-[0.3125rem] text-start text-xs text-base-700 transition-colors hover:bg-base-50 dark:text-base-200 dark:hover:bg-base-800', index === i && 'bg-base-50 dark:bg-base-800']}
          onmousedown={e => e.preventDefault()} onclick={() => add(tag)}><span class="truncate">{tag}</span></button>
      {/each}
    </div>
  </div>
{/if}
