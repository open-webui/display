# Photo frame

Rotate your own photos with captions and pause on a favorite.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/photo-frame/agent.py Kitchen
```

Pick multiple local files, or pass `--data` with a `photos` array containing `url` (HTTPS) and `caption`. Only the slide number is reported. Local selections are lost on reload. Remote URLs sent as input can be saved in history.

Watch `photoNumber` changes with `--watch` or filter `get_portal_events` by viewer and key.

## Try this prompt

> Turn this viewer into a photo frame. Use only the photos I select and show a short caption on each.

[Open the HTML](index.html) · [All examples](../README.md)
