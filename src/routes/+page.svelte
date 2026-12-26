<script lang="ts">
  import { onMount } from 'svelte';
  import Standby from '$lib/Standby.svelte';

  let html = $state<string | null>(null);
  let revision = $state(0);
  let status = $state('Connecting');
  let dark = $state(false);

  function toggleTheme() {
    dark = !dark;
    document.documentElement.classList.toggle('dark', dark);
    try { localStorage.setItem('theme', dark ? 'dark' : 'light'); } catch {}
  }

  onMount(() => {
    let saved = null;
    try { saved = localStorage.getItem('theme'); } catch {}
    dark = saved ? saved === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
    document.documentElement.classList.toggle('dark', dark);

    const stream = new EventSource('/events');
    stream.onopen = () => status = 'Connected';
    stream.onerror = () => status = 'Reconnecting';
    stream.onmessage = event => {
      html = JSON.parse(event.data);
      revision++;
    };
    return () => stream.close();
  });
</script>

<svelte:head><title>Display</title></svelte:head>

{#if html === null}
  <Standby {status} {dark} {toggleTheme} />
{:else}
  {#key revision}
    <iframe class="fixed inset-0 size-full bg-white" title="Agent content"
      sandbox="allow-scripts" srcdoc={html}></iframe>
  {/key}
{/if}
