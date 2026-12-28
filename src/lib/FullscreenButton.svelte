<script lang="ts">
  import { onMount } from 'svelte';

  let { labeled = false }: { labeled?: boolean } = $props();
  let available = $state(false);
  let active = $state(false);
  let failed = $state(false);
  const label = $derived(active ? 'Exit fullscreen' : 'Enter fullscreen');

  onMount(() => {
    const mode = matchMedia('(display-mode: fullscreen)');
    function sync() {
      active = !!document.fullscreenElement;
      // Fullscreen app windows aren't controlled by the document Fullscreen API.
      available = active || (document.fullscreenEnabled && !mode.matches);
      failed = false;
    }
    sync();
    document.addEventListener('fullscreenchange', sync);
    mode.addEventListener('change', sync);
    return () => {
      document.removeEventListener('fullscreenchange', sync);
      mode.removeEventListener('change', sync);
    };
  });

  async function toggle() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch {
      failed = true;
    }
  }
</script>

{#if available}
  <button type="button" onclick={toggle} aria-label={label} title={label}
    class={labeled ? 'flex min-h-9 w-full cursor-pointer items-center justify-between text-[0.8125rem]' : 'control'}>
    {#if labeled}{label}{/if}
    <span aria-hidden="true" class={['glyph size-4', labeled && 'me-1.5 text-base-500',
      active ? 'mask-[url(iconoir/icons/collapse.svg)]' : 'mask-[url(iconoir/icons/expand.svg)]']}></span>
  </button>
  {#if failed}
    <span role="alert" class="text-xs text-base-500">Fullscreen unavailable.</span>
  {/if}
{/if}
