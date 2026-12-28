# Bedside clock

Set a local alarm and hear a spoken briefing or a repeating chime.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/bedside-clock/agent.py Kitchen
```

Tap Set alarm to enable sound. The alarm runs only in the open page. Browser suspension can delay it. Time is local and the next occurrence is used.

Watch `alarmStatus` changes with `--watch` or filter `get_portal_events` by viewer and key.

Send new input from another terminal.

```sh
python examples/bedside-clock/agent.py Kitchen --update '{"time":"07:15","message":"Good morning. Train at eight."}'
```

## Try this prompt

> Turn the bedside tablet into a dim clock. Let me arm a morning alarm with a spoken reminder.

[Open the HTML](index.html) · [All examples](../README.md)
