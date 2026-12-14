import discord
from discord.ext import commands
from core.session import guild_manager
from utils.send_embed import send_simple_embed

class SkipTo(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(aliases=['pularpara', 'jump'], description="Pula para uma música específica.")
    async def skipto(self, ctx: commands.Context, index: int):
        session = guild_manager.get(ctx.guild.id, ctx.channel)
        session.voice_client = ctx.voice_client

        upcoming = session.queue.upcoming

        if index < 1 or index > len(upcoming):
            await send_simple_embed(
                ctx,
                'Por favor, insira um número válido correspondente a uma música na fila.',
                discord.Color.red()
            )
            return

        if not session.is_playing:
            await send_simple_embed(ctx, 'Não há música tocando no momento.', discord.Color.red())
            return

        target = upcoming[index - 1]
        del upcoming[:index - 1]
        session.refresh_preloads()

        # Aciona play_next() automaticamente, tocando agora a faixa na posição 0
        session.voice_client.stop()

        if ctx.interaction:
            await send_simple_embed(ctx, f'Pulei para a música **{target.title}** na fila!', discord.Color.blue())
        else:
            await ctx.message.add_reaction('⏭️')


async def setup(bot):
    await bot.add_cog(SkipTo(bot))
