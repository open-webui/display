<script lang="ts">
  import { onMount } from 'svelte';
  import logo from './open-webui.png';

  let { status, dark, trusted, toggleTheme, openSettings }: {
    status: string;
    dark: boolean;
    trusted: boolean;
    toggleTheme: () => void;
    openSettings: () => void;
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
  <header class="relative z-20 flex items-center gap-2 px-5">
    <img src={logo} alt="Open WebUI Portal" class="mr-auto size-7 dark:invert" />
    <button class="control relative" onclick={openSettings} aria-label="Viewer settings" title={trusted ? 'Trusted mode active · Viewer settings' : 'Viewer settings'}>
      <span aria-hidden="true" class="glyph size-4 mask-[url(iconoir/icons/settings.svg)]"></span>
      {#if trusted}<span class="trust-indicator"><span class="sr-only">Trusted mode active</span></span>{/if}
    </button>
    <button class="control" onclick={toggleTheme} aria-pressed={dark} aria-label="Dark mode" title="Toggle dark mode">
      {#if dark}
        <span aria-hidden="true" class="glyph size-4 mask-[url(iconoir/icons/sun-light.svg)]"></span>
      {:else}
        <span aria-hidden="true" class="glyph size-4 mask-[url(iconoir/icons/half-moon.svg)]"></span>
      {/if}
    </button>
    <button class="control" onclick={fullscreen} aria-label="Toggle fullscreen" title="Toggle fullscreen">
      <span aria-hidden="true" class="glyph enter-fullscreen size-4 mask-[url(iconoir/icons/expand.svg)]"></span>
      <span aria-hidden="true" class="glyph exit-fullscreen size-4 mask-[url(iconoir/icons/collapse.svg)]"></span>
    </button>
  </header>
  <main class="m-auto text-center tracking-tight">
    <time class="block pr-[.025em] text-[min(23vw,24vh,max(110px,13vw))] leading-none font-[550]">{now?.toTimeString().slice(0, 5) ?? ''}</time>
    <div id="date" class="mt-[.55em] text-[clamp(17px,2.15vw,4vh)] leading-tight text-neutral-500 dark:text-neutral-400">{now ? date.format(now) : ''}</div>
  </main>
  <footer class="m-auto text-sm text-neutral-500 dark:text-neutral-400" aria-live="polite">
    {status === 'Reconnecting' ? 'Reconnecting…' : ''}
  </footer>
</div>
