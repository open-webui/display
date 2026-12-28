# Room occupancy

Count people locally and report stable changes.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below. Enable [Trusted mode](../../GUIDE.md#configure-a-viewer) and allow the camera.

```sh
python examples/room-occupancy/agent.py Kitchen --watch
```

Loads MediaPipe Tasks Vision from jsDelivr and a model from Google on demand. The browser marks people in the camera feed and sends only the count. Three consecutive matching counts publish a number. The count is an estimate limited to the field of view. Start opens the camera. Stop or hide the page to end capture. No frames are sent through Portal.

Watch `occupancy` changes with `--watch` or filter `get_portal_events` by viewer and key.

## Try this prompt

> Watch the studio with permission. Notify me when it becomes empty or occupied. Do not store images.

[Open the HTML](index.html) · [All examples](../README.md)
