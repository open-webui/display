# Voice assistant

Send a spoken or typed command and hear an agent reply.

[Set up Portal](../README.md#run-an-example) and replace the device names below. Enable [Trusted mode](../../GUIDE.md#configure-a-device) and allow the microphone.

```sh
python examples/voice-assistant/agent.py Kitchen --watch
```

Speech recognition may use the browser vendor’s servers and can be unavailable inside an iframe. Use typed input when necessary. Only start speech input with permission from everyone present. The Python example answers time and date requests using its local clock. Replace its reply function to connect your own model.

Watch `voiceCommand` changes with `--watch` or filter `get_portal_events` by device and key.

## Try this prompt

> Listen when I tap, send my final command to the agent, then read its answer aloud.

[Open the HTML](index.html) · [All examples](../README.md)
