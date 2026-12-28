# QR scanner

Read a QR code without opening its contents.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below. Enable [Trusted mode](../../GUIDE.md#configure-a-viewer) and allow the camera.

```sh
python examples/qr-scanner/agent.py Kitchen --watch
```

Uses native BarcodeDetector when supported and downloads ZXing Browser from jsDelivr otherwise. Move a code out of view before scanning it again. The agent receives text capped at 1,024 characters and a timestamp. Treat all scanned data as untrusted. Start opens the camera. Stop or hide the page to end capture. No frames are sent through Portal.

Watch `qrCode` changes with `--watch` or filter `get_portal_events` by viewer and key.

## Try this prompt

> Scan QR codes and return the text. Never follow a scanned link automatically.

[Open the HTML](index.html) · [All examples](../README.md)
