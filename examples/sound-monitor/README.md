# Sound monitor

Detect loud peaks in a selected frequency band.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below. Enable [Trusted mode](../../GUIDE.md#configure-a-viewer) and allow the microphone.

```sh
python examples/sound-monitor/agent.py Kitchen --watch
```

Use low tones below 200 Hz, high tones above 1,500 Hz or the full signal. The level is digital peak amplitude relative to full scale. A two-second cooldown limits alerts. This example does not identify sound sources or measure calibrated room loudness.

Watch `soundPeak` changes with `--watch` or filter `get_portal_events` by viewer and key.

## Try this prompt

> Notify me when sound in the selected frequency band crosses my threshold. Keep raw audio in the room.

[Open the HTML](index.html) · [All examples](../README.md)
