import discord
from discord.ext import commands
from core.session import guild_manager
from utils.send_embed import send_simple_embed

class Previous(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(aliases=['voltar', 'prev', 'anterior'], description="Volta para a música anterior.")
    async def previous(self, ctx: commands.Context):
        if not ctx.voice_client or not ctx.voice_client.is_connected():
            await send_simple_embed(ctx, 'O bot não está conectado a um canal de voz.', discord.Color.red())
            return

        session = guild_manager.get(ctx.guild.id, ctx.channel)
        session.voice_client = ctx.voice_client

        if not session.queue.history:
            await send_simple_embed(ctx, 'Não há música anterior no histórico.', discord.Color.red())
            return

        # Evita timeout de 3s em slash commands enquanto o resolver extrai o áudio
        async with ctx.typing():
            song = await session.play_previous(ctx.channel)

        if not song:
            await send_simple_embed(ctx, 'Não foi possível reproduzir a música anterior.', discord.Color.red())
            return

        if ctx.interaction:
            await send_simple_embed(ctx, f'Voltando para: **{song.title}**', discord.Color.blue())
        else:
            await ctx.message.add_reaction('⏮️')


async def setup(bot):
    await bot.add_cog(Previous(bot))
