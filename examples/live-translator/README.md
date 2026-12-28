# Live translator

Show English and Spanish captions side by side.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below. Enable [Trusted mode](../../GUIDE.md#configure-a-viewer) and allow the microphone.

```sh
python examples/live-translator/agent.py Kitchen --watch
```

Speech recognition may use the browser vendor’s servers and can be unavailable inside an iframe. Use typed input when necessary. Only start speech input with permission from everyone present. Tap Enable translation to request the browser’s Translator model. Frame policy, device or language support may prevent this. Six common phrases work offline. For other phrases, your agent can return matching `text` and `translation` through live data.

Watch `caption` changes with `--watch` or filter `get_portal_events` by viewer and key.

Send new input from another terminal.

```sh
python examples/live-translator/agent.py Kitchen --update '{"text":"Welcome","translation":"Bienvenido"}'
```

## Try this prompt

> Caption English speech in Spanish. Show both languages and let me type a correction.

[Open the HTML](index.html) · [All examples](../README.md)
