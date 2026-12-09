import discord
from discord.ext import commands
from core.session import guild_manager
from utils.send_embed import send_simple_embed

class Skip(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(aliases=['pular', 'next'], description="Pula para a próxima música.")
    async def skip(self, ctx: commands.Context):
        session = guild_manager.get(ctx.guild.id, ctx.channel)
        session.voice_client = ctx.voice_client

        if not session.is_playing:
            if ctx.interaction:
                await send_simple_embed(ctx, 'O bot não está tocando nada.', discord.Color.red())
            return

        has_next = bool(session.queue.upcoming)

        # Parar o voice_client sem alterar o _play_token aciona automaticamente o play_next()
        session.voice_client.stop()

        if ctx.interaction:
            if has_next:
                await send_simple_embed(ctx, 'Pulando para a próxima música!', discord.Color.blue())
            else:
                await send_simple_embed(ctx, 'Não há músicas na fila para pular.', discord.Color.red())
        else:
            await ctx.message.add_reaction('⏭️')


async def setup(bot):
    await bot.add_cog(Skip(bot))
