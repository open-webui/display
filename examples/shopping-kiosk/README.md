# Shopping kiosk

Build a small order, calculate its total and send the basket to an agent.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/shopping-kiosk/agent.py Kitchen
```

Set `menu` to an array of name and price-in-cents pairs. The result has quantities and a total in cents. Verify prices in your agent before using the result.

The agent waits up to 120 seconds for `portal.resolve()`. Restart the script for another response.

## Try this prompt

> Put the café menu on the counter display and send me the order for review. Do not charge anyone.

[Open the HTML](index.html) · [All examples](../README.md)
