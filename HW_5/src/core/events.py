from collections import defaultdict
from collections.abc import Callable

class OperationRejected(ValueError):
    """Операция запрещена бизнес-правилом."""

class EventBus:
    def __init__(self):
        self._handlers = defaultdict(list)

    def subscribe(self, event: str, handler: Callable, priority: int = 0):
        self._handlers[event].append((priority, handler))

    def publish(self, event: str, payload: dict):
        handlers = self._handlers[event] + self._handlers['*']
        for _, handler in sorted(handlers, key=lambda x: x[0]):
            handler(event, payload)
        return payload
