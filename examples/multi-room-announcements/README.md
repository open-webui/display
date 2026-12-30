# Multi-room announcements

Show a spoken, 12-second announcement over the current screens.

[Set up Portal](../README.md#run-an-example) and replace the device names below.

```sh
python examples/multi-room-announcements/agent.py Kitchen Office --data '{"message":"Dinner is ready."}'
```

List one or more devices. Each sees the announcement over the current screen for 12 seconds. Keep the message short. Browser playback rules may block speech.

The line along the bottom shows how long the message stays. The standalone preview runs over the morning briefing and stays visible and silent.

## Try this prompt

> Announce dinner in the kitchen and office. Keep both displays running underneath the message.

[Open the HTML](index.html) · [All examples](../README.md)
