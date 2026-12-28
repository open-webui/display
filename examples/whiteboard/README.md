# Whiteboard

Draw with a pointer or stylus and send editable lines to the agent.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/whiteboard/agent.py Kitchen
```

Start drawing to replace the sample sketch. Only your strokes are sent. Use two ink colors, undo or clear. Each stroke contains its color and a path of coordinate pairs on a 0–1000 scale. The response includes canvas dimensions. The point limit keeps responses below Portal’s message limit.

The agent waits up to 120 seconds for `portal.resolve()`. Restart the script for another response.

## Try this prompt

> Open a whiteboard, wait for my sketch and receive its stroke coordinates.

[Open the HTML](index.html) · [All examples](../README.md)
