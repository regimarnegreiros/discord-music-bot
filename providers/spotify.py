import os
import re
import asyncio
import discord
import spotipy
from dotenv import load_dotenv
from spotipy.oauth2 import SpotifyClientCredentials
from models.song import Song
from providers.base import BaseProvider

class SpotifyProvider(BaseProvider):
    """Provedor responsável pela extração de metadados do Spotify."""

    # Padrão de URL para links do Spotify (track, album, playlist, etc.)
    SPOTIFY_REGEX = re.compile(r'^(https?://)?open\.spotify\.com/.+')

    def __init__(self) -> None:
        load_dotenv()

        self.sp = spotipy.Spotify(
            auth_manager=SpotifyClientCredentials(
                client_id=os.getenv('SPOTIPY_CLIENT_ID'),
                client_secret=os.getenv('SPOTIPY_CLIENT_SECRET')
            )
        )

    @property
    def name(self) -> str:
        return 'Spotify'

    @property
    def color(self) -> discord.Color:
        return discord.Color.from_rgb(24, 216, 96)

    @property
    def icon_file(self) -> str:
        return 'spotify-icon.png'

    @classmethod
    def matches(cls, url: str) -> bool:
        """Verifica se a URL pertence ao domínio do Spotify sem precisar instanciar a classe."""
        return cls.SPOTIFY_REGEX.match(url) is not None

    def _track_to_song(
        self,
        track: dict,
        requester: discord.Member,
        fallback_thumbnail: str = ''
    ) -> Song:
        """Converte o dicionário retornado pelo Spotipy em uma instância padronizada de Song."""
        author = ', '.join(artist['name'] for artist in track.get('artists', []))

        # Faixas retornadas dentro de um álbum não incluem o campo 'album'; usa fallback_thumbnail
        images = track.get('album', {}).get('images', [])
        thumbnail = images[0]['url'] if images else fallback_thumbnail

        return Song(
            title=track.get('name', 'Sem título'),
            author=author or 'Desconhecido',
            source_url=track.get('external_urls', {}).get('spotify', ''),
            platform='Spotify',
            requester=requester,
            thumbnail=thumbnail
        )

    async def _paginate_tracks(
        self,
        results: dict | None,
        requester: discord.Member,
        is_playlist: bool = False,
        fallback_thumbnail: str = ''
    ) -> list[Song]:
        """Percorre páginas de resultados do Spotipy convertendo itens válidos em Song."""
        songs: list[Song] = []

        while results:
            for item in results.get('items', []):
                # Em playlists, cada item encapsula o objeto da faixa na chave 'track'
                track = item.get('track') if is_playlist else item

                # Ignora faixas removidas ou indisponíveis
                if not track:
                    continue

                songs.append(self._track_to_song(track, requester, fallback_thumbnail))

            results = await asyncio.to_thread(self.sp.next, results) if results.get('next') else None

        return songs

    async def search(self, query: str, requester: discord.Member) -> list[Song]:
        """Busca textual rápida no catálogo de faixas do Spotify."""
        results = await asyncio.to_thread(self.sp.search, q=query, type='track', limit=1)

        items = results.get('tracks', {}).get('items', []) if results else []
        if not items:
            return []

        return [self._track_to_song(items[0], requester)]

    async def get_track(self, url_or_id: str, requester: discord.Member) -> Song | None:
        """Obtém os metadados de uma única faixa do Spotify."""
        track = await asyncio.to_thread(self.sp.track, url_or_id)

        if not track:
            return None

        return self._track_to_song(track, requester)

    async def get_playlist(self, url_or_id: str, requester: discord.Member) -> list[Song]:
        """Obtém todas as faixas de uma playlist do Spotify com suporte a paginação."""
        results = await asyncio.to_thread(self.sp.playlist_items, url_or_id)

        return await self._paginate_tracks(results, requester, is_playlist=True)

    async def get_album(self, url_or_id: str, requester: discord.Member) -> list[Song]:
        """Obtém todas as faixas de um álbum do Spotify aplicando a capa do álbum."""
        album = await asyncio.to_thread(self.sp.album, url_or_id)

        if not album:
            return []

        images = album.get('images', [])
        album_cover = images[0]['url'] if images else ''

        return await self._paginate_tracks(
            album.get('tracks'),
            requester,
            is_playlist=False,
            fallback_thumbnail=album_cover
        )

    async def extract(self, query: str, requester: discord.Member) -> list[Song]:
        """Roteia a entrada automaticamente para playlist, álbum, faixa ou busca textual."""
        if self.matches(query):
            if '/playlist/' in query:
                return await self.get_playlist(query, requester)

            elif '/album/' in query:
                return await self.get_album(query, requester)

            elif '/track/' in query:
                track = await self.get_track(query, requester)
                return [track] if track else []

            # Links de artista/episódio não são suportados
            return []

        # Garante que buscas textuais (ex: "minha playlist") não caiam na detecção de URL
        return await self.search(query, requester)
