import discord
from discord.ext import commands
from core.session import guild_manager
from utils.send_embed import send_simple_embed

class ClearQueue(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(aliases=['clear', 'limpar'], description="Limpa a fila.")
    async def clearqueue(self, ctx: commands.Context):
        session = guild_manager.get(ctx.guild.id, ctx.channel)

        session.queue.clear()
        session.refresh_preloads()
        await send_simple_embed(ctx, 'A fila foi limpa!', discord.Color.blue())


async def setup(bot):
    await bot.add_cog(ClearQueue(bot))
