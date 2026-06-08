from abc import ABC, abstractmethod


class Provider(ABC):
    @abstractmethod
    async def generate(self, messages: list[dict]) -> str:
        ...
