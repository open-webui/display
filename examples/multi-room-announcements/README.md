# Multi-room announcements

Show a spoken, 12-second announcement over the current screens.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/multi-room-announcements/agent.py Kitchen Office --data '{"message":"Dinner is ready."}'
```

List one or more viewers. Each sees the announcement over the current screen for 12 seconds. Keep the message short. Browser playback rules may block speech.

The standalone preview shows a sample floor plan and stays visible and silent.

## Try this prompt

> Announce dinner in the kitchen and office. Keep both displays running underneath the message.

[Open the HTML](index.html) · [All examples](../README.md)
