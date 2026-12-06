from abc import ABC, abstractmethod
from models.song import Song

class BaseResolver(ABC):
    """Interface padrão para extratores de stream de áudio sob demanda."""

    @abstractmethod
    async def resolve(self, song: Song) -> str | None:
        """Resolve e retorna a URL de áudio reproduzível pelo FFmpeg para a faixa informada."""
        pass
