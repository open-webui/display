# Motion controller

Steer a live level with your phone and send pitch and roll to the agent.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below. Enable [Trusted mode](../../GUIDE.md#configure-a-viewer) and allow Motion & orientation in Permissions.

```sh
python examples/motion-controller/agent.py Kitchen --watch
```

Orientation events may be blocked on desktop or in iframes. Dragging switches to manual control. Center stops the sensor and returns both axes to zero. Values are degrees clamped to ±90.

Watch `tilt` changes with `--watch` or filter `get_portal_events` by viewer and key.

## Try this prompt

> Use this phone as a tilt controller. Stream orientation changes while the screen is active.

[Open the HTML](index.html) · [All examples](../README.md)
