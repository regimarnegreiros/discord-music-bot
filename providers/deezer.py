import re
import asyncio
import discord
import deezer
import requests
from models.song import Song
from providers.base import BaseProvider

class DeezerProvider(BaseProvider):
    """Provedor responsável pela extração de metadados do Deezer."""

    # Padrões de URL para links completos e encurtados do Deezer
    DEEZER_REGEX = re.compile(r'^(https?://)?((www\.|link\.)?deezer\.com|deezer\.page\.link)/.+')
    SHORT_LINK_REGEX = re.compile(r'^(https?://)?(link\.deezer\.com|deezer\.page\.link)/.+')

    def __init__(self) -> None:
        self.client = deezer.Client()

    @property
    def name(self) -> str:
        return 'Deezer'

    @property
    def color(self) -> discord.Color:
        return discord.Color.from_rgb(161, 56, 255)

    @property
    def icon_file(self) -> str:
        return 'deezer-icon.png'

    @classmethod
    def matches(cls, url: str) -> bool:
        """Verifica se a URL pertence ao domínio do Deezer sem precisar instanciar a classe."""
        return cls.DEEZER_REGEX.match(url) is not None

    def _extract_id(self, url_or_id: str) -> int | None:
        """Extrai o ID numérico a partir de uma URL (com ou sem query string) ou string de ID."""
        raw_id = url_or_id.split('?')[0].rstrip('/').split('/')[-1]

        if raw_id.isdigit():
            return int(raw_id)

        return None

    async def _resolve_short_link(self, url: str) -> str:
        """Segue redirecionamentos de links curtos do Deezer para obter a URL final."""
        response = await asyncio.to_thread(requests.head, url, allow_redirects=True, timeout=10)

        return response.url

    def _get_cover(self, entity) -> str:
        """Obtém a maior capa disponível de um álbum ou entidade do Deezer."""
        if not entity:
            return ''

        return (
            getattr(entity, 'cover_xl', None)
            or getattr(entity, 'cover_big', None)
            or getattr(entity, 'cover_medium', None)
            or ''
        )

    def _track_to_song(
        self,
        track,
        requester: discord.Member,
        fallback_thumbnail: str = ''
    ) -> Song:
        """Converte um objeto Track do deezer-python em uma instância padronizada de Song."""
        artist = getattr(track, 'artist', None)
        author = getattr(artist, 'name', None) if artist else None

        # Prioriza fallback_thumbnail (em álbuns evita requisições lazy extras por faixa)
        thumbnail = fallback_thumbnail or self._get_cover(getattr(track, 'album', None))

        return Song(
            title=getattr(track, 'title', 'Sem título'),
            author=author or 'Desconhecido',
            source_url=getattr(track, 'link', ''),
            platform='Deezer',
            requester=requester,
            thumbnail=thumbnail
        )

    async def search(self, query: str, requester: discord.Member) -> list[Song]:
        """Busca textual rápida no catálogo de faixas do Deezer."""
        def _fetch():
            results = self.client.search(query)
            return results[0] if results else None

        track = await asyncio.to_thread(_fetch)

        if not track:
            return []

        return [self._track_to_song(track, requester)]

    async def get_track(self, url_or_id: str, requester: discord.Member) -> Song | None:
        """Obtém os metadados de uma única faixa do Deezer."""
        track_id = self._extract_id(url_or_id)

        if track_id is None:
            return None

        track = await asyncio.to_thread(self.client.get_track, track_id)

        if not track:
            return None

        return self._track_to_song(track, requester)

    async def get_playlist(self, url_or_id: str, requester: discord.Member) -> list[Song]:
        """Obtém todas as faixas de uma playlist do Deezer."""
        playlist_id = self._extract_id(url_or_id)

        if playlist_id is None:
            return []

        def _fetch():
            playlist = self.client.get_playlist(playlist_id)
            return list(playlist.tracks) if playlist else []

        tracks = await asyncio.to_thread(_fetch)

        return [self._track_to_song(track, requester) for track in tracks]

    async def get_album(self, url_or_id: str, requester: discord.Member) -> list[Song]:
        """Obtém todas as faixas de um álbum do Deezer aplicando a capa do álbum."""
        album_id = self._extract_id(url_or_id)

        if album_id is None:
            return []

        def _fetch():
            album = self.client.get_album(album_id)
            if not album:
                return '', []

            cover = self._get_cover(album)
            return cover, list(album.tracks)

        album_cover, tracks = await asyncio.to_thread(_fetch)

        return [
            self._track_to_song(track, requester, fallback_thumbnail=album_cover)
            for track in tracks
        ]

    async def extract(self, query: str, requester: discord.Member) -> list[Song]:
        """Roteia a entrada automaticamente para playlist, álbum, faixa ou busca textual."""
        if self.matches(query):
            # Links encurtados precisam ser resolvidos antes de identificar o tipo de entidade
            url = await self._resolve_short_link(query) if self.SHORT_LINK_REGEX.match(query) else query

            if '/playlist/' in url:
                return await self.get_playlist(url, requester)

            elif '/album/' in url:
                return await self.get_album(url, requester)

            elif '/track/' in url:
                track = await self.get_track(url, requester)
                return [track] if track else []

            # Links de artista/perfil não são suportados
            return []

        # Garante que buscas textuais (ex: "minha playlist") não caiam na detecção de URL
        return await self.search(query, requester)
