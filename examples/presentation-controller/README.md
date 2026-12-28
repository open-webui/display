# Presentation controller

Drive a presentation on several viewers from one controller.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/presentation-controller/agent.py Kitchen Office
```

List the controller first, followed by one or more audience viewers. Keep Python running to relay slide changes. Supply a `slides` array of title and body pairs with `--data`. Slide numbers start at zero.

Watch `slide` changes with `--watch` or filter `get_portal_events` by viewer and key.

## Try this prompt

> Use the kitchen display as my presenter remote and keep the office screen on the same slide.

[Open the HTML](index.html) · [All examples](../README.md)
