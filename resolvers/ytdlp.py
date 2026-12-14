import asyncio
import re
import time
from urllib.parse import parse_qs, urlparse
import yt_dlp
from config.ydl import YDL_OPTIONS
from models.song import Song
from resolvers.base import BaseResolver
from providers.youtube import YouTubeProvider

class YTDLPResolver(BaseResolver):
    """Extrator de stream de áudio sob demanda utilizando yt-dlp."""

    FALLBACK_STREAM_TTL = 1800.0
    LIVE_STREAM_TTL = 600.0
    MAX_DURATION_MARGIN = 14400.0
    _EXPIRE_PATH_REGEX = re.compile(r'/expire/(\d+)')

    def _extract(self, query: str) -> dict | None:
        """Executa a extração síncrona com fechamento seguro do cliente YoutubeDL."""
        with yt_dlp.YoutubeDL(YDL_OPTIONS) as ydl:
            return ydl.extract_info(query, download=False)

    def _extract_expiry(
        self,
        stream_url: str,
        duration: float | None = None,
        is_live: bool = False
    ) -> float:
        """Extrai o timestamp de expiração da URL e ajusta pela duração ou tipo da transmissão."""
        now = time.time()
        parsed = urlparse(stream_url)

        expire: float | None = None
        path_match = self._EXPIRE_PATH_REGEX.search(parsed.path)

        if path_match:
            expire = float(path_match.group(1))
        else:
            query_expire = parse_qs(parsed.query).get('expire')
            if query_expire:
                try:
                    expire = float(query_expire[0])
                except ValueError:
                    expire = None

        if expire is not None:
            if is_live:
                return min(expire, now + self.LIVE_STREAM_TTL)

            # Desconta a duração da faixa para garantir que segmentos HLS não expirem durante a execução
            if isinstance(duration, (int, float)) and duration > 0:
                return expire - min(float(duration), self.MAX_DURATION_MARGIN)

            return expire

        return now + (self.LIVE_STREAM_TTL if is_live else self.FALLBACK_STREAM_TTL)

    async def resolve(self, song: Song) -> str | None:
        """Resolve a URL final de áudio reproduzível pelo FFmpeg no momento de tocar."""
        if song.platform == 'YouTube' and song.source_url:
            query = song.source_url
        elif song.author and song.author != 'Desconhecido':
            query = f'ytsearch:{song.title} {song.author}'
        else:
            query = f'ytsearch:{song.title}'

        info = await asyncio.to_thread(self._extract, query)

        if not info:
            song.clear_stream()
            return None

        # Buscas via 'ytsearch:' retornam lista de resultados; ignora entradas nulas
        if 'entries' in info:
            entries = [entry for entry in info['entries'] if entry]
            if not entries:
                song.clear_stream()
                return None

            info = entries[0]

        stream_url = info.get('url')

        if not stream_url:
            song.clear_stream()
            return None

        song.stream_url = stream_url
        song.stream_expires_at = self._extract_expiry(
            stream_url,
            duration=info.get('duration'),
            is_live=bool(info.get('is_live'))
        )

        # Playlists flat do YouTube podem chegar sem thumbnail nos metadados iniciais
        if song.platform == 'YouTube' and not song.thumbnail:
            thumbnail = YouTubeProvider.select_thumbnail(info)
            if thumbnail:
                song.thumbnail = thumbnail

        return stream_url
