import discord
from discord.ext import commands
from core.session import guild_manager
from utils.send_embed import send_simple_embed

class Remove(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(aliases=['remover'], description="Remove música da fila.")
    async def remove(self, ctx: commands.Context, index: int):
        session = guild_manager.get(ctx.guild.id, ctx.channel)

        # Converte posição 1-based informada pelo usuário para índice 0-based da TrackQueue
        removed_song = session.queue.remove(index - 1)

        if not removed_song:
            await send_simple_embed(ctx, 'Índice inválido. Por favor, forneça um índice válido.', discord.Color.red())
            return

        session.refresh_preloads()
        await send_simple_embed(ctx, f'Removido da fila: **{removed_song.title}**', discord.Color.blue())


async def setup(bot):
    await bot.add_cog(Remove(bot))
