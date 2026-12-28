# Kitchen assistant

Cook a recipe step by step, time each stage and request a camera check.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/kitchen-assistant/agent.py Kitchen --watch
```

Each step is one ring of the dial, and its blocks sink as the time goes. Start pauses and resumes the timer. Pass your own `recipe` and `steps` with `--data`, where a step is a name, seconds and an optional detail. With the camera enabled, **Check with camera** tells the watching agent to request a single image using `get_portal_media`. The agent saves it to a new local JPEG for review. It makes no food safety assessment. Supply your own review with `--update`.

Watch `kitchen` changes with `--watch` or filter `get_portal_events` by viewer and key.

Send new input from another terminal.

```sh
python examples/kitchen-assistant/agent.py Kitchen --update '{"feedback":"Toss once more before serving."}'
```

## Try this prompt

> Guide me through lemon pasta. Show the current step, start a timer when I tap and check the pan only when I request a photo.

[Open the HTML](index.html) · [All examples](../README.md)
