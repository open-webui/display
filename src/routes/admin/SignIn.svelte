<script lang="ts">
  import logo from '$lib/open-webui.png';

  let { key = $bindable(), loading, error, signIn }: {
    key: string; loading: boolean; error: string; signIn: () => void;
  } = $props();
  let show = $state(false);
</script>

<main class="admin flex min-h-dvh flex-col bg-white p-6 text-base-900 dark:bg-black dark:text-base-100">
  <img src={logo} alt="" class="fixed top-0 left-0 m-10 size-6 rounded-full dark:invert" />
  <form class="m-auto flex w-full -translate-y-[clamp(0px,calc(8dvh-2rem),2.25rem)] flex-col sm:max-w-xs" onsubmit={e => { e.preventDefault(); show = false; signIn(); }}>
    <h1 class="text-base font-medium tracking-tight">Sign in to Portal</h1>
    <label for="key" class="mt-5 mb-1 block text-xs text-base-800 dark:text-base-200">API key</label>
    <div class="flex h-7 items-center rounded-lg border border-base-100/50 bg-base-50/40 px-2 transition-colors focus-within:border-blue-400 dark:border-white/[.04] dark:bg-white/[.03] dark:focus-within:border-blue-500">
      <input id="key" type={show ? 'text' : 'password'} placeholder="Enter your API key" required autocomplete="current-password"
        class="min-w-0 flex-1 bg-transparent text-xs text-base-700 outline-hidden placeholder:text-base-300 dark:text-base-300 dark:placeholder:text-base-700"
        bind:value={key} disabled={loading} />
      <button type="button" class="tip min-w-6 ps-2 text-base-400 transition hover:text-base-700 dark:text-base-500 dark:hover:text-base-300"
        aria-label={show ? 'Hide API key' : 'Show API key'} aria-pressed={show} onclick={() => show = !show}>
        {#if show}
          <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/eye-closed.svg)]"></span>
        {:else}
          <span aria-hidden="true" class="glyph mask-[url(iconoir/icons/eye.svg)]"></span>
        {/if}
      </button>
    </div>
    {#if error}<p class="mt-2 text-xs text-base-700 dark:text-base-300" role="alert">{error}</p>{/if}
    <button class="mt-5 flex h-7 items-center justify-center rounded-lg bg-base-900 px-2.5 text-xs font-normal text-white transition hover:bg-black dark:bg-base-100 dark:text-base-900 dark:hover:bg-white" disabled={loading}>
      {loading ? 'Signing in…' : 'Sign in'}
    </button>
  </form>
</main>
