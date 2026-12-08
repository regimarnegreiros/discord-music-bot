import discord
from discord.ext import commands
from core.session import guild_manager
from utils.send_embed import send_simple_embed

class Exit(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(aliases=['sair', 'disconnect'], description="Sai do canal de voz.")
    async def exit(self, ctx: commands.Context):
        voice_client = ctx.guild.voice_client

        if not voice_client:
            await send_simple_embed(ctx, 'O bot não está atualmente em um canal de voz!', discord.Color.red())
            return

        # Desconecta preservando a sessão e a fila do servidor em memória
        session = guild_manager.get(ctx.guild.id, ctx.channel)
        session.voice_client = voice_client
        await session.disconnect()

        if ctx.interaction:
            message = await send_simple_embed(ctx, 'Saindo do canal de voz!', discord.Color.green())
            await message.add_reaction('👋')
        else:
            await ctx.message.add_reaction('👋')


async def setup(bot):
    await bot.add_cog(Exit(bot))
