# Gesture controls

Control a reading queue with hand gestures.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below. Enable [Trusted mode](../../GUIDE.md#configure-a-viewer) and allow the camera.

```sh
python examples/gesture-controls/agent.py Kitchen --watch
```

Loads MediaPipe Tasks Vision from jsDelivr and a model from Google on demand. Hand tracking runs in the browser. The hand markers stay on this viewer. Thumbs up and down advance and go back. Open palm starts autoplay. A fist pauses it. Relax your hand between commands. Start opens the camera. Stop or hide the page to end capture. No frames are sent through Portal.

Watch `gesture` changes with `--watch` or filter `get_portal_events` by viewer and key.

## Try this prompt

> Let me move through a reading queue using thumbs up and down. Pause on a closed fist and resume on an open palm.

[Open the HTML](index.html) · [All examples](../README.md)
