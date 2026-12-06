import os
import asyncio
import discord
from config.colors import COLOR
from config.ffmpeg import FFMPEG_OPTIONS
from core.queue import TrackQueue
from models.song import Song
from providers import PROVIDER_BY_NAME
from resolvers.base import BaseResolver
from resolvers.ytdlp import YTDLPResolver
from utils.send_embed import send_simple_embed


class GuildSession:
    """Mantém o estado isolado de fila, voz e mensagens de um servidor do Discord."""

    def __init__(self, guild_id: int, resolver: BaseResolver | None = None) -> None:
        self.guild_id: int = guild_id
        self.queue: TrackQueue = TrackQueue()
        self.resolver: BaseResolver = resolver or YTDLPResolver()

        self.voice_client: discord.VoiceClient | None = None
        self.text_channel: discord.abc.Messageable | None = None
        self.now_playing_msg: discord.Message | None = None

        # Token incremental que invalida callbacks antigos quando stop(), disconnect() ou play_previous() interrompe o áudio
        self._play_token: int = 0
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

    def _after_play(self, error: Exception | None, token: int) -> None:
        """Callback executado em thread separada pelo discord.py ao finalizar o áudio."""
        if error:
            print(f'Erro durante a reprodução (guild {self.guild_id}): {error}')

        if token != self._play_token:
            return

        # Se desconectou inesperadamente, não consome a fila em segundo plano
        if self._loop and self.voice_client and self.voice_client.is_connected():
            asyncio.run_coroutine_threadsafe(self.play_next(), self._loop)

    def _build_now_playing(self, song: Song) -> tuple[discord.Embed, discord.File | None]:
        """Monta o embed e o ícone anexo da música que começou a tocar."""
        provider_cls = PROVIDER_BY_NAME.get(song.platform)
        color = provider_cls.color if provider_cls else discord.Color.blue()
        icon_name = provider_cls.icon_file if provider_cls else None

        description = f'[{song.title}]({song.source_url})' if song.source_url else song.title

        embed = discord.Embed(title='Tocando agora', description=description, color=color)

        icon_file = None
        if icon_name and os.path.exists(f'icons/{icon_name}'):
            icon_file = discord.File(f'icons/{icon_name}', filename=icon_name)
            embed.set_author(
                name=song.platform,
                icon_url=f'attachment://{icon_name}',
                url=f'https://{song.platform.lower()}.com/'
            )
        else:
            embed.set_author(name=song.platform)

        if song.thumbnail:
            embed.set_thumbnail(url=song.thumbnail)

        if song.author and song.author != 'Desconhecido':
            embed.add_field(name='Artista', value=song.author)

        if song.requester:
            embed.set_footer(
                text=f'Adicionado por {song.requester.display_name}',
                icon_url=song.requester.display_avatar.url
            )

        return embed, icon_file

    async def _play_song(self, song: Song) -> bool:
        """Resolve o stream sob demanda, inicia o playback e envia o embed no último chat ativo."""
        if not self.voice_client or not self.voice_client.is_connected():
            return False

        await self.clear_now_playing_msg()

        try:
            stream_url = await self.resolver.resolve(song)
        except Exception as e:
            print(f'Erro ao resolver áudio ({song.title}): {e}')
            stream_url = None

        if not stream_url:
            if self.text_channel:
                await send_simple_embed(
                    self.text_channel,
                    f'Não foi possível reproduzir **{song.title}**.',
                    discord.Color.red()
                )
            return False

        # Garante que o bot não desconectou enquanto o yt-dlp resolvia o stream
        if not self.voice_client or not self.voice_client.is_connected():
            return False

        self._loop = asyncio.get_running_loop()
        self._play_token += 1
        token = self._play_token

        source = discord.FFmpegPCMAudio(stream_url, **FFMPEG_OPTIONS)
        self.voice_client.play(source, after=lambda err, t=token: self._after_play(err, t))

        if self.text_channel:
            embed, icon_file = self._build_now_playing(song)
            send_kwargs = {'embed': embed, 'silent': True}

            if icon_file:
                send_kwargs['file'] = icon_file

            self.now_playing_msg = await self.text_channel.send(**send_kwargs)

        print(f'{COLOR["BLUE"]}Tocando agora: {COLOR["RESET"]}{song.title}')

        return True

    async def play_next(
        self,
        text_channel: discord.abc.Messageable | None = None
    ) -> Song | None:
        """Avança a fila e toca a próxima música válida no canal de voz."""
        if text_channel is not None:
            self.text_channel = text_channel

        if not self.voice_client or not self.voice_client.is_connected():
            return None

        while True:
            song = self.queue.next()

            if not song:
                await self.clear_now_playing_msg()

                if self.text_channel:
                    await send_simple_embed(
                        self.text_channel,
                        'A fila de músicas terminou. Adicione mais músicas para continuar ouvindo!',
                        discord.Color.blue()
                    )
                return None

            if await self._play_song(song):
                return song

            # Interrompe o loop caso o canal de voz tenha caído durante a tentativa
            if not self.voice_client or not self.voice_client.is_connected():
                return None

    async def play_previous(
        self,
        text_channel: discord.abc.Messageable | None = None
    ) -> Song | None:
        """Volta para a faixa anterior do histórico e reinicia a reprodução."""
        if text_channel is not None:
            self.text_channel = text_channel

        if not self.voice_client or not self.voice_client.is_connected():
            return None

        song = self.queue.previous()

        if not song:
            return None

        if self.voice_client.is_playing() or self.voice_client.is_paused():
            self._play_token += 1
            self.voice_client.stop()

        if await self._play_song(song):
            return song

        return None

    async def stop(self) -> None:
        """Interrompe a reprodução atual e limpa as próximas faixas da fila."""
        self.queue.clear()
        self.queue.current = None

        if self.voice_client and (self.voice_client.is_playing() or self.voice_client.is_paused()):
            self._play_token += 1
            self.voice_client.stop()

        await self.clear_now_playing_msg()

    async def disconnect(self) -> None:
        """Desconecta do canal de voz preservando a sessão e a fila para futuras reconexões."""
        if self.queue.current:
            self.queue.upcoming.insert(0, self.queue.current)
            self.queue.current = None

        if self.voice_client:
            self._play_token += 1

            if self.voice_client.is_playing() or self.voice_client.is_paused():
                self.voice_client.stop()

            if self.voice_client.is_connected():
                await self.voice_client.disconnect()

            self.voice_client = None

        await self.clear_now_playing_msg()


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
