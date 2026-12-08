import discord
from discord.ext import commands
from core.session import guild_manager
from utils.send_embed import send_simple_embed

class Join(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(aliases=['entrar', 'connect'], description="Entra no canal de voz.")
    async def join(self, ctx: commands.Context):
        if not ctx.author.voice:
            await send_simple_embed(
                ctx,
                'Você precisa estar em um canal de voz para usar este comando!',
                discord.Color.red()
            )
            return

        channel = ctx.author.voice.channel
        voice_client = ctx.voice_client

        if voice_client:
            if voice_client.channel == channel:
                msg_text = 'Já estou conectado a este canal de voz!'
            else:
                await voice_client.move_to(channel)
                msg_text = 'Conectado ao canal de voz!'
        else:
            voice_client = await channel.connect(timeout=30.0, reconnect=True)
            msg_text = 'Conectado ao canal de voz!'

        session = guild_manager.get(ctx.guild.id, ctx.channel)
        session.voice_client = voice_client

        # Se o bot caiu no meio de uma faixa sem passar por disconnect(), devolve-a ao topo da fila
        if not session.is_playing and session.queue.current:
            session.queue.upcoming.insert(0, session.queue.current)
            session.queue.current = None

        # Retoma automaticamente a fila preservada do servidor ao reconectar
        if not session.is_playing and session.queue.upcoming:
            await session.play_next(ctx.channel)

        if ctx.interaction:
            message = await send_simple_embed(ctx, msg_text, discord.Color.green())
            await message.add_reaction('✅')
        else:
            await ctx.message.add_reaction('✅')


async def setup(bot):
    await bot.add_cog(Join(bot))
