# Morning briefing

Put the forecast, top priority, appointments and a headline on one screen.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/morning-briefing/agent.py Kitchen
```

The clock and date use local time. Replace the sample agenda, forecast and headline with data from your agent. No account connections are required.


Send new input from another terminal.

```sh
python examples/morning-briefing/agent.py Kitchen --update '{"weather":"21° · Sunny","priority":"Review sketches","agenda":[["10:15","Studio visit"],["14:00","Garden walk"]],"headline":"News · Gallery opens at noon"}'
```

## Try this prompt

> Show my morning briefing in the kitchen. Use my calendar, local forecast and one news headline. Update it when an appointment changes.

[Open the HTML](index.html) · [All examples](../README.md)
