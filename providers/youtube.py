import re
import asyncio
import discord
import yt_dlp
from models.song import Song
from providers.base import BaseProvider
from config.ydl import YDL_OPTIONS, YDL_OPTIONS_FLAT

class YouTubeProvider(BaseProvider):
    """Provedor responsável pela extração de metadados do YouTube."""

    # Padrões de URL para vídeos e playlists do YouTube
    YOUTUBE_REGEX = re.compile(r'^(https?://)?(www\.|music\.|m\.)?(youtube\.com|youtu\.be)/.+')
    PLAYLIST_REGEX = re.compile(r'^(https?://)?(www\.|music\.|m\.)?youtube\.com/(playlist\?|.*[?&]list=)[A-Za-z0-9_-]+')

    name = 'YouTube'
    color = discord.Color.from_rgb(255, 0, 0)
    icon_file = 'youtube-icon.png'

    @classmethod
    def matches(cls, url: str) -> bool:
        """Verifica se a URL pertence ao domínio do YouTube sem precisar instanciar a classe."""
        return cls.YOUTUBE_REGEX.match(url) is not None

    @staticmethod
    def select_thumbnail(info: dict) -> str:
        """Seleciona a capa quadrada (1:1) de maior resolução do yt-dlp, com fallback para thumbnail padrão."""
        thumbnails = info.get('thumbnails') or []

        square_thumbnails = [
            thumb for thumb in thumbnails
            if isinstance(thumb, dict)
            and thumb.get('url')
            and type(thumb.get('width')) in (int, float)
            and type(thumb.get('height')) in (int, float)
            and thumb['width'] > 0
            and thumb['width'] == thumb['height']
        ]

        if square_thumbnails:
            return max(square_thumbnails, key=lambda thumb: thumb['width'])['url']

        return info.get('thumbnail') or ''

    def _normalize_url(self, url: str) -> str:
        """Converte music.youtube.com e m.youtube.com para www.youtube.com, evitando o redirect do yt-dlp."""
        return re.sub(
            r'^(https?://)?(?:music|m)\.youtube\.com',
            lambda m: f"{m.group(1) or 'https://'}www.youtube.com",
            url,
            flags=re.IGNORECASE
        )

    def _extract_info(self, query: str, options: dict) -> dict | None:
        """Executa a extração síncrona com fechamento seguro do cliente YoutubeDL."""
        with yt_dlp.YoutubeDL(options) as ydl:
            return ydl.extract_info(query, download=False)

    def _entry_to_song(self, entry: dict, requester: discord.Member) -> Song:
        """Converte o dicionário bruto retornado pelo yt-dlp em uma instância padronizada de Song."""
        # Obtém o autor (pode vir como 'uploader' ou lista 'artists' no yt-dlp)
        author = entry.get('uploader') or entry.get('artists')
        if isinstance(author, list):
            author = ', '.join(author)

        # Garante que a URL seja absoluta caso venha apenas o ID do vídeo
        source_url = entry.get('webpage_url') or entry.get('url')
        if source_url and not source_url.startswith('http'):
            source_url = f"https://www.youtube.com/watch?v={source_url}"

        return Song(
            title=entry.get('title', 'Sem título'),
            author=author or 'Desconhecido',
            source_url=source_url or '',
            platform='YouTube',
            requester=requester,
            thumbnail=self.select_thumbnail(entry)
        )

    async def search(self, query: str, requester: discord.Member) -> list[Song]:
        """Busca textual rápida via 'ytsearch:', ignorando transmissões ao vivo."""
        info = await asyncio.to_thread(
            self._extract_info,
            f"ytsearch:{query}",
            YDL_OPTIONS_FLAT
        )

        if not info or not info.get('entries'):
            return []

        first = info['entries'][0]

        # Se o primeiro resultado for uma live stream, refaz a busca excluindo lives
        if first.get('live_status') == 'is_live':
            info = await asyncio.to_thread(
                self._extract_info,
                f"ytsearch:{query} -live",
                YDL_OPTIONS_FLAT
            )
            if not info or not info.get('entries'):
                return []
            first = info['entries'][0]

        return [self._entry_to_song(first, requester)]

    async def get_track(self, url_or_id: str, requester: discord.Member) -> Song | None:
        """Obtém os metadados de um único vídeo do YouTube."""
        info = await asyncio.to_thread(
            self._extract_info,
            self._normalize_url(url_or_id),
            YDL_OPTIONS
        )

        if not info:
            return None

        return self._entry_to_song(info, requester)

    async def get_playlist(self, url_or_id: str, requester: discord.Member) -> list[Song]:
        """Extrai apenas os metadados em lote de uma playlist (modo flat, sem baixar áudio antecipado)."""
        info = await asyncio.to_thread(
            self._extract_info,
            self._normalize_url(url_or_id),
            YDL_OPTIONS_FLAT
        )

        if not info or not info.get('entries'):
            return []

        return [self._entry_to_song(entry, requester) for entry in info['entries'] if entry]

    async def extract(self, query: str, requester: discord.Member) -> list[Song]:
        """Roteia a entrada automaticamente para playlist, vídeo individual ou busca textual."""
        # Se for link de playlist sem parâmetro de vídeo único ('v=')
        if self.PLAYLIST_REGEX.match(query) and 'v=' not in query:
            return await self.get_playlist(query, requester)

        # Se for link direto de vídeo
        elif self.matches(query):
            track = await self.get_track(query, requester)
            return [track] if track else []

        # Caso contrário, trata como busca por nome
        return await self.search(query, requester)
