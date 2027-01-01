<script lang="ts">
  import { onMount } from 'svelte';
  import logo from './open-webui.png';

  let { identity, name, ready }: {
    identity: string; name: string; ready: (assigned: string) => void;
  } = $props();

  let code = $state('');
  let message = $state('Connecting…');
  let denied = $state(false);
  let timer: number;
  const controller = new AbortController();

  async function request(id?: string) {
    denied = false;
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]);
    try {
      const response = await fetch(id ? '/pairings/' + id : '/pairings', {
        ...(!id && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ identity, name }) }),
        redirect: 'error', signal
      });
      if (response.status === 404 && id) return void retry();
      if (response.status === 403) {
        code = '';
        message = 'Pairing blocked. Check the Portal address.';
        return;
      }
      if (!response.ok) throw Error();
      const state = await response.json();
      if (controller.signal.aborted) return;
      if (state.status === 'approved' || state.status === 'open') {
        ready(state.name ?? '');
        return;
      }
      if (state.status === 'denied') {
        code = '';
        denied = true;
        message = 'Request declined';
        return;
      }
      code = state.code;
      message = 'Waiting for approval';
      timer = window.setTimeout(() => request(state.id), 2000);
    } catch {
      if (controller.signal.aborted) return;
      message = 'Reconnecting…';
      timer = window.setTimeout(() => request(id), 5000);
    }
  }

  function retry() {
    code = '';
    message = 'Connecting…';
    void request();
  }

  onMount(() => {
    void request();
    return () => { controller.abort(); clearTimeout(timer); };
  });
</script>

<main class="grid min-h-dvh place-items-center bg-white px-6 text-center text-base-900 dark:bg-black dark:text-white">
  <div class="-translate-y-[4vh]">
    <img src={logo} class="mx-auto mb-5 size-9 rounded-full dark:invert" alt="Portal" />
    <h1 class="text-base font-medium" aria-live="polite">{message}</h1>
    {#if code}
      <p class="mt-2 text-3xl font-medium tracking-widest tabular-nums">{code.slice(0,3)} {code.slice(3)}</p>
      <p class="mt-4 text-xs text-base-600 dark:text-base-400">
        Approve this device in
        <a href="/admin#devices" target="_blank" rel="noopener" class="underline underline-offset-2">Portal Admin → Devices</a>
      </p>
    {:else if denied}
      <button class="mt-4 h-7 cursor-pointer rounded-lg bg-base-100 px-2.5 text-xs text-base-800 transition-colors hover:bg-base-200 dark:bg-white/[.08] dark:text-base-100 dark:hover:bg-base-800" onclick={retry}>Request again</button>
    {/if}
  </div>
</main>
