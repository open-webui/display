# Approval terminal

Ask for an explicit yes or no and return the decision to the waiting agent.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/approval-terminal/agent.py Kitchen --data '{"id":"focus-week","question":"Add five focus blocks?","detail":"Next week · Monday to Friday, 9–10 AM"}'
```

The sample shows the proposed blocks on next week’s calendar. For a different request, send your own question, detail and ID to show a general review screen. The example returns a decision and an ID. It does not modify a calendar. A timeout, disconnect or rejected request is never consent. A viewer response alone cannot authenticate the person who clicked.

The agent waits up to 120 seconds for `portal.resolve()`. Restart the script for another response.

## Try this prompt

> Ask me to approve the five calendar changes. Wait for my decision and treat a timeout as no approval.

[Open the HTML](index.html) · [All examples](../README.md)
