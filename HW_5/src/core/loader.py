from importlib.metadata import entry_points
from .module import BankModule, ModuleContext
from .registry import Registry
from .events import EventBus
from .cli import CommandRegistry


def load_modules(config):
    ctx = ModuleContext(config, Registry(), EventBus(), CommandRegistry())
    entries = {ep.name: ep for ep in entry_points(group='iu8.bank.modules')}
    modules = []
    names = config['modules']['enabled']
    if len(set(names)) != len(names):
        raise ValueError('Повтор плагина в config.toml')
    for name in names:
        if name not in entries:
            raise ValueError(f'Плагин {name} не установлен (выполните pip install -e .)')
        module = entries[name].load()()
        if not isinstance(module, BankModule):
            raise TypeError(name)
        module.initialize(ctx)
        modules.append(module)
    for module in modules:
        module.register_commands(ctx)
    return ctx
