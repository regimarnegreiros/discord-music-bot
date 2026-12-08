import discord
from discord.ext import commands
from core.session import guild_manager
from utils.send_embed import send_simple_embed

class Stop(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(aliases=['parar'], description="Para de tocar e limpa a fila de músicas")
    async def stop(self, ctx: commands.Context):
        session = guild_manager.get(ctx.guild.id, ctx.channel)
        session.voice_client = ctx.voice_client

        if not ctx.interaction:
            await ctx.message.add_reaction('🛑')

        if session.is_playing or session.queue.upcoming:
            await session.stop()

            if ctx.interaction:
                await send_simple_embed(ctx, 'Parando de tocar!', discord.Color.blue())
        elif ctx.interaction:
            await send_simple_embed(ctx, 'O bot não está tocando nada.', discord.Color.red())


async def setup(bot):
    await bot.add_cog(Stop(bot))
