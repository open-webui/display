# Doorbell

Announce a visitor and return an acknowledgement to the agent.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/doorbell/agent.py Kitchen --data '{"visitor":"The delivery is here."}'
```

An external doorbell event can launch the script. Pass an optional `photo` HTTPS URL you control. Use non-sensitive sample material because screen HTML is saved. Speech may require a tap. No lock is operated.

The agent waits up to 120 seconds for `portal.resolve()`. Restart the script for another response.

## Try this prompt

> Show a visitor alert in the kitchen with the entry camera snapshot I provide. Read the message aloud and wait for my reply.

[Open the HTML](index.html) · [All examples](../README.md)
