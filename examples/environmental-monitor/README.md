# Environmental monitor

Plot temperature history, display humidity and report changes in the comfort band.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/environmental-monitor/agent.py Kitchen --watch
```

The initial history is sample data. Feed numeric Celsius and relative humidity readings with `--update`. The graph keeps up to 120 readings. An optional `history` array seeds the chart. Set the title with `name` in `--data`.

Watch `temperatureBand` changes with `--watch` or filter `get_portal_events` by viewer and key.

Send new input from another terminal.

```sh
python examples/environmental-monitor/agent.py Kitchen --update '{"temperature":27.2,"humidity":48,"low":18,"high":26}'
```

## Try this prompt

> Show greenhouse readings as a live graph. Notify me when the temperature leaves the range I set.

[Open the HTML](index.html) · [All examples](../README.md)
