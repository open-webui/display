# Family dashboard

Share a weekly schedule, reminders and a shopping list.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/family-dashboard/agent.py Kitchen
```

The first day is today. Select a day, add groceries or check them off. The agent receives the checked item names. A new input replaces the local list.

Watch `pickedUp` changes with `--watch` or filter `get_portal_events` by viewer and key.

Send new input from another terminal.

```sh
python examples/family-dashboard/agent.py Kitchen --update '{"week":[["17:30    Choir"]],"shopping":["Bread","Milk"],"reminder":"Pack the music folder"}'
```

## Try this prompt

> Put the family schedule and shopping list on the hallway screen. Track which groceries have been picked up.

[Open the HTML](index.html) · [All examples](../README.md)
