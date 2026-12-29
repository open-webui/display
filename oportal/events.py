"""Wake screens, followers and Admin after stores change."""

import asyncio
from collections.abc import Callable


class StoreEvents:
    def __init__(self):
        self.changed = asyncio.Event()
        self.on_data: list[Callable] = []
        self.on_stores: list[Callable] = []

    def publish_data(self):
        self.changed.set()
        self.changed = asyncio.Event()
        for listener in self.on_data:
            listener()

    def publish_stores(self):
        for listener in self.on_stores:
            listener()


store_events = StoreEvents()
