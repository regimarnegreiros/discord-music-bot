import discord
from discord.ext import commands
from core.session import guild_manager
from utils.send_embed import send_simple_embed

class Shuffle(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(aliases=['random', 'embaralhar', 'aleatorizar'], description="Embaralha a fila.")
    async def shuffle(self, ctx: commands.Context):
        session = guild_manager.get(ctx.guild.id, ctx.channel)

        if not session.queue.upcoming:
            await send_simple_embed(
                ctx,
                'Não há músicas na fila para colocar no aleatório. Adicione algumas músicas primeiro!',
                discord.Color.red()
            )
            return

        session.queue.shuffle()
        session.refresh_preloads()
        await send_simple_embed(ctx, 'A fila de músicas foi embaralhada!', discord.Color.blue())


async def setup(bot):
    await bot.add_cog(Shuffle(bot))
