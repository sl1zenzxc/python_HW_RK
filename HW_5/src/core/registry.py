class Registry:
    def __init__(self):
        self._services = {}

    def register(self, contract, service):
        if contract in self._services:
            raise ValueError(f'Сервис уже зарегистрирован: {contract.__name__}')
        self._services[contract] = service

    def get(self, contract):
        if contract not in self._services:
            raise ValueError(f'Не подключён сервис: {contract.__name__}')
        return self._services[contract]
