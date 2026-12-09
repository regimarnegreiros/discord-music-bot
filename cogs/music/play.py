import discord
from discord.ext import commands
from cogs.music._player import enqueue_and_play
from providers import PROVIDERS, BaseProvider, YouTubeProvider
from utils.send_embed import send_simple_embed

class Play(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._providers: dict[type[BaseProvider], BaseProvider] = {}

    def _get_provider(self, provider_cls: type[BaseProvider]) -> BaseProvider:
        """Instancia cada provedor sob demanda e reutiliza a instância nas próximas chamadas."""
        if provider_cls not in self._providers:
            self._providers[provider_cls] = provider_cls()

        return self._providers[provider_cls]

    @commands.hybrid_command(aliases=['p'], description="Adiciona uma música à fila.")
    async def play(self, ctx: commands.Context, *, search: str):
        provider_cls = next((cls for cls in PROVIDERS if cls.matches(search)), None)

        # Rejeita links desconhecidos antes de cair na busca textual do YouTube
        if provider_cls is None and search.startswith(('http://', 'https://')):
            await send_simple_embed(ctx, 'Este link não é válido!', discord.Color.red())
            return

        provider = self._get_provider(provider_cls or YouTubeProvider)

        await enqueue_and_play(ctx, provider, search)


async def setup(bot):
    await bot.add_cog(Play(bot))
