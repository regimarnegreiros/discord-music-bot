import asyncio
import discord
from core.queue import TrackQueue
from resolvers.base import BaseResolver
from resolvers.ytdlp import YTDLPResolver

class GuildSession:
    """Mantém o estado isolado de fila, voz e mensagens de um servidor do Discord."""

    def __init__(self, guild_id: int, resolver: BaseResolver | None = None) -> None:
        self.guild_id: int = guild_id
        self.queue: TrackQueue = TrackQueue()
        self.resolver: BaseResolver = resolver or YTDLPResolver()

        self.voice_client: discord.VoiceClient | None = None
        self.text_channel: discord.abc.Messageable | None = None
        self.now_playing_msg: discord.Message | None = None

        # Evita disparar play_next() automaticamente quando stop() ou play_previous() interrompe o áudio
        self._suppress_after: bool = False
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def is_playing(self) -> bool:
        """Indica se há áudio sendo reproduzido atualmente no canal de voz."""
        return bool(self.voice_client and self.voice_client.is_playing())

    async def clear_now_playing_msg(self) -> None:
        """Remove a mensagem anterior de 'Tocando agora', ignorando caso já tenha sido apagada."""
        if not self.now_playing_msg:
            return

        msg = self.now_playing_msg
        self.now_playing_msg = None

        try:
            await msg.delete()
        except discord.HTTPException:
            pass


class GuildManager:
    """Gerencia as sessões ativas (GuildSession) isoladas por servidor."""

    def __init__(self) -> None:
        self._sessions: dict[int, GuildSession] = {}

    def get(
        self,
        guild_id: int,
        text_channel: discord.abc.Messageable | None = None
    ) -> GuildSession:
        """Retorna a sessão do servidor, atualizando o último canal de texto quando informado."""
        if guild_id not in self._sessions:
            self._sessions[guild_id] = GuildSession(guild_id)

        session = self._sessions[guild_id]

        # Atualiza o canal de texto para que "Tocando agora" seja sempre enviado no chat do último comando
        if text_channel is not None:
            session.text_channel = text_channel

        return session

    def remove(self, guild_id: int) -> GuildSession | None:
        """Remove e descarta a sessão do servidor (usado apenas ao sair por inatividade)."""
        return self._sessions.pop(guild_id, None)


guild_manager = GuildManager()
