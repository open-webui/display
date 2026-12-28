# Serial monitor

Read newline-delimited values and send a line to a connected microcontroller.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below. Enable [Trusted mode](../../GUIDE.md#configure-a-viewer) and allow Serial in Permissions.

```sh
python examples/serial-monitor/agent.py Kitchen --watch
```

Match the baud rate to your device. For example, call `Serial.begin(9600)` in Arduino setup and `Serial.println(analogRead(A0))` every 500 ms in the loop. The chart keeps 180 numeric readings. Portal receives at most four lines per second, capped at 256 characters. Only typed lines are sent to the device.

Watch `serialLine` changes with `--watch` or filter `get_portal_events` by viewer and key.

## Try this prompt

> Plot readings from my Arduino at 9600 baud. Give me a manual field for sending text to the board.

[Open the HTML](index.html) · [All examples](../README.md)
