import os
import asyncio
import discord
from config.colors import COLOR
from config.ffmpeg import FFMPEG_OPTIONS
from core.audio import PreloadedFFmpegPCMAudio
from core.queue import TrackQueue
from models.song import Song
from providers import PROVIDER_BY_NAME
from resolvers.base import BaseResolver
from resolvers.ytdlp import YTDLPResolver
from utils.send_embed import send_simple_embed


class GuildSession:
    """Mantém o estado isolado de fila, voz e mensagens de um servidor do Discord."""

    # Limite de falhas seguidas ao carregar faixas antes de interromper e preservar o restante da fila
    MAX_CONSECUTIVE_FAILURES = 3

    def __init__(self, guild_id: int, resolver: BaseResolver | None = None) -> None:
        self.guild_id: int = guild_id
        self.queue: TrackQueue = TrackQueue()
        self.resolver: BaseResolver = resolver or YTDLPResolver()

        self.voice_client: discord.VoiceClient | None = None
        self.text_channel: discord.abc.Messageable | None = None
        self.now_playing_msg: discord.Message | None = None

        # Token incremental que invalida callbacks antigos quando stop(), disconnect() ou play_previous() interrompe o áudio
        self._play_token: int = 0
        self._finished_token: int = 0
        self._loop: asyncio.AbstractEventLoop | None = None

        # Serializa transições de reprodução (play_next, play_previous, stop e disconnect)
        self._play_lock: asyncio.Lock = asyncio.Lock()
        self._is_loading: bool = False
        self._warming_source: PreloadedFFmpegPCMAudio | None = None

        # Controle isolado por servidor das tasks de pré-carregamento fora do _play_lock
        self._preload_tasks: dict[int, asyncio.Task[str | None]] = {}
        self._preload_semaphore: asyncio.Semaphore = asyncio.Semaphore(1)

    @property
    def is_playing(self) -> bool:
        """Indica se há áudio sendo reproduzido atualmente no canal de voz."""
        return bool(self.voice_client and self.voice_client.is_playing())

    @property
    def is_busy(self) -> bool:
        """Indica se há áudio tocando ou uma transição de faixa em andamento."""
        return self.is_playing or self._is_loading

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

    def _after_play(
        self,
        error: Exception | None,
        token: int,
        song: Song | None = None
    ) -> None:
        """Callback executado em thread separada pelo discord.py ao finalizar o áudio."""
        if error:
            print(f'Erro durante a reprodução (guild {self.guild_id}): {error}')
            if song:
                song.clear_stream()

        self._finished_token = token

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

    def cancel_preloads(self) -> None:
        """Cancela todas as tasks de pré-carregamento em andamento na sessão."""
        for task in self._preload_tasks.values():
            if not task.done():
                task.cancel()

        self._preload_tasks.clear()

    def refresh_preloads(self) -> None:
        """Atualiza o pré-carregamento da janela adjacente (upcoming[0] e history[-1])."""
        if not self.voice_client or not self.voice_client.is_connected():
            self.cancel_preloads()
            return

        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return

        targets: list[Song] = []
        if self.queue.upcoming:
            targets.append(self.queue.upcoming[0])

        if self.queue.history and self.queue.history[-1] not in targets:
            targets.append(self.queue.history[-1])

        keep_ids = {id(song) for song in targets}

        # Evita cancelar a task de preload que _play_song possa estar aguardando no momento
        if self._is_loading and self.queue.current:
            keep_ids.add(id(self.queue.current))

        for song_id, task in list(self._preload_tasks.items()):
            if song_id not in keep_ids or task.done():
                self._preload_tasks.pop(song_id, None)
                if not task.done():
                    task.cancel()

        for song in targets:
            if song.has_valid_stream:
                continue

            song_id = id(song)
            if song_id in self._preload_tasks:
                continue

            if song.stream_url:
                song.clear_stream()

            self._preload_tasks[song_id] = asyncio.create_task(self._preload_song(song))

    async def _preload_song(self, song: Song) -> str | None:
        """Resolve o stream de uma faixa em segundo plano sem propagar erros para o chat."""
        song_id = id(song)
        current_task = asyncio.current_task()

        try:
            async with self._preload_semaphore:
                if song.has_valid_stream:
                    return song.stream_url

                return await self.resolver.resolve(song)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            song.clear_stream()
            print(f'Erro ao pré-carregar áudio ({song.title}): {e}')
            return None
        finally:
            if self._preload_tasks.get(song_id) is current_task:
                self._preload_tasks.pop(song_id, None)

    async def _resolve_song(self, song: Song, token: int) -> tuple[str | None, bool]:
        """Obtém o stream reutilizando cache válido, task em voo ou resolução sob demanda."""
        if song.has_valid_stream:
            return song.stream_url, True

        if song.stream_url:
            song.clear_stream()

        task = self._preload_tasks.get(id(song))
        if task and not task.done():
            try:
                stream_url = await task
            except asyncio.CancelledError:
                if not task.cancelled():
                    raise

                if token != self._play_token:
                    return None, False
            else:
                return stream_url, False

        if token != self._play_token:
            return None, False

        try:
            return await self.resolver.resolve(song), False
        except Exception as e:
            song.clear_stream()
            print(f'Erro ao resolver áudio ({song.title}): {e}')
            return None, False

    def _abort_warming(self) -> None:
        """Interrompe imediatamente um pré-aquecimento de FFmpeg em andamento."""
        source = self._warming_source
        if source:
            source.abort()

    async def _start_playback(self, song: Song, stream_url: str, token: int) -> bool:
        """Pré-aquece o primeiro frame do FFmpeg e inicia o playback no voice_client."""
        source = PreloadedFFmpegPCMAudio(stream_url, **FFMPEG_OPTIONS)
        self._warming_source = source

        try:
            ready = await asyncio.to_thread(source.warmup)
        except Exception:
            source.cleanup()
            raise
        finally:
            if self._warming_source is source:
                self._warming_source = None

        if token != self._play_token or not self.voice_client or not self.voice_client.is_connected():
            source.cleanup()
            return False

        if not ready:
            err = source._current_error or RuntimeError('FFmpeg encerrou antes de produzir áudio.')
            source.cleanup()
            raise err

        try:
            self.voice_client.play(
                source,
                after=lambda err, t=token, s=song: self._after_play(err, t, s)
            )
        except Exception:
            source.cleanup()
            raise

        return True

    async def _play_song(self, song: Song) -> bool:
        """Resolve o stream, inicia o playback, envia o embed e agenda o pré-carregamento."""
        if not self.voice_client or not self.voice_client.is_connected():
            return False

        # O token é gerado antes do resolve para que stop() e disconnect() invalidem a transição em andamento
        self._play_token += 1
        token = self._play_token

        await self.clear_now_playing_msg()

        stream_url, from_cache = await self._resolve_song(song, token)

        if token != self._play_token:
            return False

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

        try:
            if not await self._start_playback(song, stream_url, token):
                return False
        except Exception as e:
            song.clear_stream()
            started = False

            # Se a URL em cache falhou na abertura do FFmpeg, tenta re-resolver uma vez sob demanda
            if from_cache and token == self._play_token:
                stream_url, _ = await self._resolve_song(song, token)

                if token != self._play_token:
                    return False

                if stream_url and self.voice_client and self.voice_client.is_connected():
                    try:
                        if not await self._start_playback(song, stream_url, token):
                            return False
                        started = True
                    except Exception as retry_err:
                        song.clear_stream()
                        e = retry_err

            if not started:
                if token != self._play_token or not self.voice_client or not self.voice_client.is_connected():
                    return False

                print(f'Erro ao iniciar playback ({song.title}): {e}')
                if self.text_channel:
                    await send_simple_embed(
                        self.text_channel,
                        f'Não foi possível reproduzir **{song.title}**.',
                        discord.Color.red()
                    )
                return False

        if self.text_channel:
            embed, icon_file = self._build_now_playing(song)
            send_kwargs = {'embed': embed, 'silent': True}

            if icon_file:
                send_kwargs['file'] = icon_file

            msg = await self.text_channel.send(**send_kwargs)

            # Se a faixa falhou ou foi interrompida durante o envio, descarta o embed em vez de deixá-lo órfão
            if token != self._play_token or self._finished_token == token:
                try:
                    await msg.delete()
                except discord.HTTPException:
                    pass
            else:
                self.now_playing_msg = msg

        if token == self._play_token and self._finished_token != token:
            self.refresh_preloads()

        print(f'{COLOR["BLUE"]}Tocando agora: {COLOR["RESET"]}{song.title}')

        return True

    async def play_next(
        self,
        text_channel: discord.abc.Messageable | None = None
    ) -> Song | None:
        """Avança a fila e toca a próxima música válida no canal de voz."""
        if text_channel is not None:
            self.text_channel = text_channel

        async with self._play_lock:
            if not self.voice_client or not self.voice_client.is_connected():
                return None

            # Outra transição já iniciou o áudio enquanto esta aguardava o lock
            if self.voice_client.is_playing() or self.voice_client.is_paused():
                return None

            self._is_loading = True

            try:
                return await self._advance_queue()
            finally:
                self._is_loading = False

    async def _advance_queue(self) -> Song | None:
        """Percorre a fila até tocar uma faixa, interrompendo após falhas consecutivas."""
        failures = 0

        while True:
            song = self.queue.next()

            if not song:
                self.refresh_preloads()
                await self.clear_now_playing_msg()

                if self.text_channel:
                    await send_simple_embed(
                        self.text_channel,
                        'A fila de músicas terminou. Adicione mais músicas para continuar ouvindo!',
                        discord.Color.blue()
                    )
                return None

            expected_token = self._play_token + 1

            if await self._play_song(song):
                return song

            # Interrompe se stop()/disconnect() invalidou a transição ou o canal de voz caiu
            if (
                self._play_token != expected_token
                or not self.voice_client
                or not self.voice_client.is_connected()
            ):
                return None

            failures += 1

            if failures >= self.MAX_CONSECUTIVE_FAILURES:
                await self.clear_now_playing_msg()

                if self.text_channel:
                    await send_simple_embed(
                        self.text_channel,
                        'Reprodução interrompida após várias falhas consecutivas ao carregar músicas. '
                        'O restante da fila foi preservado.',
                        discord.Color.red()
                    )
                return None

    async def play_previous(
        self,
        text_channel: discord.abc.Messageable | None = None
    ) -> Song | None:
        """Volta para a faixa anterior do histórico e reinicia a reprodução."""
        if text_channel is not None:
            self.text_channel = text_channel

        async with self._play_lock:
            if not self.voice_client or not self.voice_client.is_connected():
                return None

            song = self.queue.previous()

            if not song:
                return None

            self._is_loading = True

            try:
                if self.voice_client.is_playing() or self.voice_client.is_paused():
                    self._play_token += 1
                    self.voice_client.stop()

                if await self._play_song(song):
                    return song

                return None
            finally:
                self._is_loading = False

    async def stop(self) -> None:
        """Interrompe a reprodução atual e limpa as próximas faixas da fila."""
        # Invalida antes do lock para abortar qualquer resolve() ou preload em andamento
        self._play_token += 1
        self.cancel_preloads()
        self._abort_warming()

        async with self._play_lock:
            self.cancel_preloads()
            self.queue.clear()
            self.queue.current = None

            if self.voice_client and (self.voice_client.is_playing() or self.voice_client.is_paused()):
                self.voice_client.stop()

            await self.clear_now_playing_msg()

    async def disconnect(self) -> None:
        """Desconecta do canal de voz preservando a sessão e a fila para futuras reconexões."""
        self._play_token += 1
        self.cancel_preloads()
        self._abort_warming()

        async with self._play_lock:
            self.cancel_preloads()

            if self.queue.current:
                self.queue.upcoming.insert(0, self.queue.current)
                self.queue.current = None

            if self.voice_client:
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
        session = self._sessions.pop(guild_id, None)
        if session:
            session.cancel_preloads()
        return session

    async def disconnect_all(self) -> None:
        """Desconecta todas as sessões de voz ativas durante o encerramento do bot."""
        for session in list(self._sessions.values()):
            try:
                await session.disconnect()
            except Exception as e:
                print(f'Erro ao desconectar sessão (guild {session.guild_id}): {e}')


guild_manager = GuildManager()
