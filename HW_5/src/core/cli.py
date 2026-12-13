import shlex
from .events import OperationRejected

class CommandRegistry:
    def __init__(self):
        self.commands = {}
        self.register('help', self.help, 'список команд')

    def register(self, name, handler, usage):
        if name in self.commands:
            raise ValueError(f'Повтор команды: {name}')
        self.commands[name] = (handler, usage)

    def help(self, *args):
        if args:
            raise ValueError('help не принимает параметры')
        return '\n'.join(f'{name}: {usage}' for name, (_, usage) in self.commands.items()) + '\nexit: выход'

    def execute(self, line):
        parts = shlex.split(line)
        if not parts:
            return None
        if parts[0] not in self.commands:
            raise OperationRejected('Неизвестная команда; введите help')
        handler, usage = self.commands[parts[0]]
        import inspect
        try:
            inspect.signature(handler).bind(*parts[1:])
        except TypeError as exc:
            raise OperationRejected(usage) from exc
        return handler(*parts[1:])
