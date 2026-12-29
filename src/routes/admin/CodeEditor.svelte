<script module lang="ts">
  const languages = {
    html: () => import('@codemirror/lang-html').then(m => m.html()),
    json: () => import('@codemirror/lang-json').then(m => m.json())
  };
</script>

<script lang="ts">
  import { onMount } from 'svelte';
  import { basicSetup, EditorView } from 'codemirror';
  import { keymap, placeholder as hint } from '@codemirror/view';
  import { Annotation, Compartment, EditorState, Prec } from '@codemirror/state';
  import { indentWithTab } from '@codemirror/commands';
  import { indentUnit } from '@codemirror/language';
  import { oneDark } from '@codemirror/theme-one-dark';

  let { value = $bindable(''), language, label, placeholder = '', readonly = false, autofocus = false, save }: {
    value?: string; language: keyof typeof languages; label: string; placeholder?: string; readonly?: boolean; autofocus?: boolean; save: () => void;
  } = $props();

  let container: HTMLDivElement;
  // CodeMirror normalizes line endings, so only report what the user changes.
  const external = Annotation.define<boolean>();
  const grammar = new Compartment();
  let view = $state.raw<EditorView>();
  const theme = new Compartment();
  const editable = new Compartment();
  const colors = () => document.documentElement.classList.contains('dark') ? oneDark : [];
  const locked = (value: boolean) => EditorState.readOnly.of(value);

  onMount(() => {
    const editor = new EditorView({
      parent: container,
      state: EditorState.create({
        doc: value,
        extensions: [
          Prec.highest(keymap.of([{ key: 'Mod-s', preventDefault: true, run: () => { save(); return true; } }])),
          basicSetup, grammar.of([]), indentUnit.of('  '), keymap.of([indentWithTab]), hint(placeholder),
          language === 'json' ? EditorView.lineWrapping : [],
          EditorView.contentAttributes.of({ 'aria-label': label }),
          theme.of(colors()), editable.of(locked(readonly)),
          EditorView.updateListener.of(update => { if (update.docChanged && !update.transactions.some(t => t.annotation(external))) value = update.state.doc.toString(); })
        ]
      })
    });
    view = editor;
    let open = true;
    void languages[language]().then(extension => { if (open) editor.dispatch({ effects: grammar.reconfigure(extension) }); });
    if (autofocus) editor.focus();
    const observer = new MutationObserver(() => editor.dispatch({ effects: theme.reconfigure(colors()) }));
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
    return () => { open = false; observer.disconnect(); editor.destroy(); };
  });

  $effect(() => {
    const text = value;
    if (view && !view.state.doc.eq(view.state.toText(text)))
      view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: text }, annotations: external.of(true) });
  });
  $effect(() => view?.dispatch({ effects: editable.reconfigure(locked(readonly)) }));
</script>

<div bind:this={container} class="editor h-full min-w-0 overflow-hidden text-xs"></div>

<style>
  /* Sit on the panel instead of CodeMirror's own background. */
  .editor :global(.cm-editor) { height: 100%; background: transparent; outline: none }
  .editor :global(.cm-scroller) { font-family: var(--font-mono, ui-monospace, monospace); line-height: 1.6 }
  .editor :global(.cm-gutters) { border: 0; background: transparent; color: var(--color-base-400) }
  :global(.dark) .editor :global(.cm-gutters) { color: var(--color-base-700) }
  .editor :global(.cm-activeLine), .editor :global(.cm-activeLineGutter) {
    background: color-mix(in oklab, currentColor 4%, transparent)
  }
</style>
