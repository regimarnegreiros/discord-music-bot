from dataclasses import dataclass
import time
from typing import Literal
import discord

@dataclass
class Song:
    # Folga de segurança antes do vencimento da URL para evitar falha ao abrir ou durante o stream
    STREAM_EXPIRY_MARGIN = 300.0

    title: str
    author: str
    source_url: str
    platform: Literal['YouTube', 'Spotify', 'Deezer']
    requester: discord.Member
    thumbnail: str
    stream_url: str | None = None
    stream_expires_at: float | None = None

    @property
    def has_valid_stream(self) -> bool:
        """Indica se a URL em cache ainda está dentro da janela segura de validade."""
        return bool(
            self.stream_url
            and self.stream_expires_at is not None
            and time.time() < self.stream_expires_at - self.STREAM_EXPIRY_MARGIN
        )

    def clear_stream(self) -> None:
        """Remove o cache de URL de stream e seu horário de expiração."""
        self.stream_url = None
        self.stream_expires_at = None
