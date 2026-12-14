import discord
from discord.ext import commands
from core.session import guild_manager
from utils.send_embed import send_simple_embed

class Move(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(aliases=['mover'], description="Move uma música na fila.")
    async def move(self, ctx: commands.Context, from_index: int, to_index: int):
        session = guild_manager.get(ctx.guild.id, ctx.channel)

        # Converte posições 1-based informadas pelo usuário para índices 0-based da TrackQueue
        moved = session.queue.move(from_index - 1, to_index - 1)

        if not moved:
            await send_simple_embed(ctx, 'Índice inválido. Por favor, forneça índices válidos.', discord.Color.red())
            return

        session.refresh_preloads()
        song = session.queue.upcoming[to_index - 1]
        await send_simple_embed(
            ctx,
            f'Movido **{song.title}** da posição {from_index} para a posição {to_index}.',
            discord.Color.blue()
        )


async def setup(bot):
    await bot.add_cog(Move(bot))
