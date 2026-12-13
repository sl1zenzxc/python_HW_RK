from abc import ABC, abstractmethod
from dataclasses import dataclass
from .registry import Registry
from .events import EventBus
from .cli import CommandRegistry
from .protocols import Repository

@dataclass
class ModuleContext:
    config: dict
    registry: Registry
    bus: EventBus
    cli: CommandRegistry

    @property
    def repo(self) -> Repository:
        return self.registry.get(Repository)

class BankModule(ABC):
    @abstractmethod
    def initialize(self, ctx: ModuleContext): ...

    def register_commands(self, ctx: ModuleContext):
        pass
