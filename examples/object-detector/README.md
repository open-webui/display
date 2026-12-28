# Object detector

Identify everyday objects and report their names.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below. Enable [Trusted mode](../../GUIDE.md#configure-a-viewer) and allow the camera.

```sh
python examples/object-detector/agent.py Kitchen --watch
```

Loads MediaPipe Tasks Vision from jsDelivr and a model from Google on demand. The browser marks detected objects on the video. The markers stay on this viewer. The output is a sorted array of distinct class labels above a 50% score threshold. Start opens the camera. Stop or hide the page to end capture. No frames are sent through Portal.

Watch `objects` changes with `--watch` or filter `get_portal_events` by viewer and key.

## Try this prompt

> Identify objects on my desk locally. Tell me when a cup appears.

[Open the HTML](index.html) · [All examples](../README.md)
