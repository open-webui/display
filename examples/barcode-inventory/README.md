# Barcode inventory

Scan barcodes or type product codes to count stock.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below. Enable [Trusted mode](../../GUIDE.md#configure-a-viewer) and allow the camera.

```sh
python examples/barcode-inventory/agent.py Kitchen --watch
```

Uses native BarcodeDetector when supported and downloads ZXing Browser from jsDelivr otherwise. Move a code out of view before scanning it again. Repeated reads within two seconds are ignored. Manual entry also works. Counts are per page session. Start opens the camera. Stop or hide the page to end capture. No frames are sent through Portal.

Watch `inventory` changes with `--watch` or filter `get_portal_events` by viewer and key.

## Try this prompt

> Count each item I scan, show running quantities and send the latest item count to the agent.

[Open the HTML](index.html) · [All examples](../README.md)
