from discord.ext import commands
from cogs.music._player import enqueue_and_play
from providers.deezer import DeezerProvider

class PlayDeezer(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.provider = DeezerProvider()

    @commands.hybrid_command(aliases=['dz'], description="Adiciona música/playlist/álbum do Deezer.")
    async def deezer(self, ctx: commands.Context, *, search: str):
        await enqueue_and_play(ctx, self.provider, search)


async def setup(bot):
    await bot.add_cog(PlayDeezer(bot))
