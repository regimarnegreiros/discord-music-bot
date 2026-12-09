from providers.base import BaseProvider
from providers.youtube import YouTubeProvider
from providers.spotify import SpotifyProvider
from providers.deezer import DeezerProvider

# Registro central de provedores suportados (fonte única de verdade para roteamento e metadados visuais)
PROVIDERS: tuple[type[BaseProvider], ...] = (
    YouTubeProvider,
    SpotifyProvider,
    DeezerProvider,
)

PROVIDER_BY_NAME: dict[str, type[BaseProvider]] = {
    provider.name: provider for provider in PROVIDERS
}
