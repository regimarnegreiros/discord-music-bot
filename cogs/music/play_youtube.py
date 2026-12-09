from discord.ext import commands
from cogs.music._player import enqueue_and_play
from providers.youtube import YouTubeProvider

class PlayYoutube(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.provider = YouTubeProvider()

    @commands.hybrid_command(aliases=['yt'], description="Adiciona música/playlist do YouTube.")
    async def youtube(self, ctx: commands.Context, *, search: str):
        await enqueue_and_play(ctx, self.provider, search)


async def setup(bot):
    await bot.add_cog(PlayYoutube(bot))
