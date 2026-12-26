<script lang="ts">
  import { onMount } from 'svelte';

  let { status, dark, toggleTheme }: {
    status: string;
    dark: boolean;
    toggleTheme: () => void;
  } = $props();

  let now = $state<Date>();
  const date = new Intl.DateTimeFormat('en-US', { weekday: 'long', month: 'long', day: 'numeric' });

  onMount(() => {
    let timer: ReturnType<typeof setTimeout>;
    function tick() {
      now = new Date();
      timer = setTimeout(tick, 60000 - now.getTime() % 60000);
    }
    tick();
    return () => clearTimeout(timer);
  });

  function fullscreen() {
    if (document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen();
  }
</script>

<div class="grid h-dvh grid-rows-[4rem_1fr_4rem]">
  <header class="flex items-center gap-2 px-5">
    <span class="mr-auto tracking-tight">Open WebUI Display</span>
    <button class="control" onclick={toggleTheme} aria-pressed={dark} aria-label="Dark mode" title="Toggle dark mode">
      <svg class="dark:hidden" viewBox="0 0 24 24"><path d="M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10Z"/></svg>
      <svg class="hidden dark:block" viewBox="0 0 24 24">
        <circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>
      </svg>
    </button>
    <button class="control" onclick={fullscreen} aria-label="Toggle fullscreen" title="Toggle fullscreen">
      <svg viewBox="0 0 24 24">
        <path class="expand" d="M3 8V3H8M16 3H21V8M21 16V21H16M8 21H3V16"/>
        <path class="collapse" d="M3 8H8V3M16 3V8H21M21 16H16V21M8 21V16H3"/>
      </svg>
    </button>
  </header>
  <main class="m-auto text-center tracking-tight">
    <time class="block pr-[.025em] text-[min(23vw,24vh,max(110px,13vw))] leading-none font-[550]">{now?.toTimeString().slice(0, 5) ?? ''}</time>
    <div id="date" class="mt-[.55em] text-[clamp(17px,2.15vw,4vh)] leading-tight text-neutral-500 dark:text-neutral-400">{now ? date.format(now) : ''}</div>
  </main>
  <footer data-live={status === 'Connected' ? '' : undefined} aria-live="polite"
    class="flex items-center justify-center gap-2 text-[13px] text-neutral-500 before:size-2 before:rounded-full before:bg-amber-500 data-live:before:bg-green-500 dark:text-neutral-400">{status}</footer>
</div>
