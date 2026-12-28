# Document scanner

Capture a page, read its text locally and review it before sharing.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below. Enable [Trusted mode](../../GUIDE.md#configure-a-viewer) and allow the camera.

```sh
python examples/document-scanner/agent.py Kitchen --watch
```

Frame an English page and tap Scan. Tesseract.js loads its worker, engine and English language data from the network. Review up to 6,000 characters before choosing Send text. Start opens the camera. Stop or hide the page to end capture. No frames are sent through Portal.

Watch `documentText` changes with `--watch` or filter `get_portal_events` by viewer and key.

## Try this prompt

> Help me scan a printed page. Let me correct the text before sending it back.

[Open the HTML](index.html) · [All examples](../README.md)
