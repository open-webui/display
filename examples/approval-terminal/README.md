# Approval terminal

Ask for an explicit yes or no and return the decision to the waiting agent.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/approval-terminal/agent.py Kitchen --data '{"id":"focus-week","question":"Add five focus blocks?","detail":"Next week · Monday to Friday, 9–10 AM"}'
```

The sample hangs the proposed blocks over next week’s calendar. Approve and they land. For a different request, send your own question, detail and ID. The screen counts down the two minutes the agent waits, then locks. The example returns a decision and an ID. It does not modify a calendar. A timeout, disconnect or rejected request is never consent. A viewer response alone cannot authenticate the person who clicked.

The agent waits up to 120 seconds for `portal.resolve()`. Restart the script for another response.

## Try this prompt

> Ask me to approve the five calendar changes. Wait for my decision and treat a timeout as no approval.

[Open the HTML](index.html) · [All examples](../README.md)
