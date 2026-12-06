import asyncio
import yt_dlp
from config.ydl import YDL_OPTIONS
from models.song import Song
from resolvers.base import BaseResolver

class YTDLPResolver(BaseResolver):
    """Extrator de stream de áudio sob demanda utilizando yt-dlp."""

    def _extract(self, query: str) -> dict | None:
        """Executa a extração síncrona com fechamento seguro do cliente YoutubeDL."""
        with yt_dlp.YoutubeDL(YDL_OPTIONS) as ydl:
            return ydl.extract_info(query, download=False)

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
            return None

        # Buscas via 'ytsearch:' retornam lista de resultados; ignora entradas nulas
        if 'entries' in info:
            entries = [entry for entry in info['entries'] if entry]
            if not entries:
                return None

            info = entries[0]

        stream_url = info.get('url')

        if not stream_url:
            return None

        song.stream_url = stream_url

        # Playlists flat do YouTube podem chegar sem thumbnail nos metadados iniciais
        if not song.thumbnail and info.get('thumbnail'):
            song.thumbnail = info['thumbnail']

        return stream_url
