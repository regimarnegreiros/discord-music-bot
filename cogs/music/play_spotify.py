from discord.ext import commands
from cogs.music._player import enqueue_and_play
from providers.spotify import SpotifyProvider

class PlaySpotify(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.provider = SpotifyProvider()

    @commands.hybrid_command(aliases=['sp'], description="Adiciona música/playlist/álbum do Spotify.")
    async def spotify(self, ctx: commands.Context, *, search: str):
        await enqueue_and_play(ctx, self.provider, search)


async def setup(bot):
    await bot.add_cog(PlaySpotify(bot))
