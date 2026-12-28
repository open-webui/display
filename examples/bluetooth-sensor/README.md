# Bluetooth sensor

Read the battery level of a nearby Bluetooth Low Energy device.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below. Enable [Trusted mode](../../GUIDE.md#configure-a-viewer) and allow Bluetooth in Permissions.

```sh
python examples/bluetooth-sensor/agent.py Kitchen --watch
```

Use a compatible Bluetooth Low Energy peripheral offering service 0x180F and characteristic 0x2A19. Notifications are used when supported. Read again refreshes the level. Only the percentage goes to the agent.

Watch `batteryPercent` changes with `--watch` or filter `get_portal_events` by viewer and key.

## Try this prompt

> Connect to the battery service of the device I choose and alert me when it drops below 20 percent.

[Open the HTML](index.html) · [All examples](../README.md)
