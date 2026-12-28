# Interactive forms

Collect a meal preference, headcount and optional note in a single response.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/interactive-forms/agent.py Kitchen
```

Choose one dish and set 1–16 guests. Change the menu with `--data` and a `choices` array. Only submission returns the answers.

The agent waits up to 120 seconds for `portal.resolve()`. Restart the script for another response.

## Try this prompt

> Ask the team for their lunch choice and number of guests. Return the completed form as JSON.

[Open the HTML](index.html) · [All examples](../README.md)
