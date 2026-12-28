# Quiz tutor

Answer a question and get a harder challenge or a hint based on the answer.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/quiz-tutor/agent.py Kitchen
```

A correct first answer advances to the outer planets. An incorrect answer unlocks a review question. The result includes the score and answers.

The agent waits up to 120 seconds for `portal.resolve()`. Restart the script for another response.

## Try this prompt

> Teach me about planets with an adaptive astronomy quiz. Send my final score to the agent.

[Open the HTML](index.html) · [All examples](../README.md)
