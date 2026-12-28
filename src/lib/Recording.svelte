<script lang="ts">
  import type { startCapture } from './capture.svelte';

  let { session }: { session: ReturnType<typeof startCapture> } = $props();
  const job = $derived(session.job);
  const label = $derived(job.type === 'image' ? 'Taking a photo' : job.type === 'audio' ? 'Recording audio' :
    job.audio ? 'Recording video with audio' : 'Recording silent video');
</script>

<div role="status" class="pointer-events-none fixed inset-x-0 bottom-[max(1rem,env(safe-area-inset-bottom))] z-30 mx-auto flex w-fit items-center gap-2 rounded-full border border-base-200/60 bg-white/90 px-3 py-2 text-xs font-medium text-base-800 shadow-[0_6px_24px_-4px_rgba(0,0,0,0.1)] backdrop-blur-md dark:border-base-800/40 dark:bg-base-900/90 dark:text-base-100">
  <span aria-hidden="true" class={['size-1.5 rounded-full', session.sending ? 'bg-base-300 dark:bg-base-600' : 'bg-red-500 motion-safe:animate-pulse']}></span>
  <div class="flex items-center gap-1" aria-hidden="true">
    {#if job.type === 'image'}
      <span class="glyph size-4 mask-[url(iconoir/icons/camera.svg)]"></span>
    {:else if job.type === 'video'}
      <span class="glyph size-4 mask-[url(iconoir/icons/video-camera.svg)]"></span>
    {/if}
    {#if job.type === 'audio' || job.audio}
      <span class="glyph size-4 mask-[url(iconoir/icons/microphone.svg)]"></span>
    {/if}
  </div>
  {session.sending ? 'Sending…' : label}
</div>
