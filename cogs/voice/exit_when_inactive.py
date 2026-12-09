import asyncio
from discord.ext import commands
from core.session import guild_manager

class ExitWhenInactive(commands.Cog):
    INACTIVITY_TIMEOUT = 300

    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        bot_voice_state = member.guild.voice_client

        if not bot_voice_state or before.channel != bot_voice_state.channel or after.channel == bot_voice_state.channel:
            return

        for _ in range(self.INACTIVITY_TIMEOUT):
            await asyncio.sleep(1)

            # Cancela o contador se o bot foi desconectado manualmente ou alguém entrou na chamada
            if (
                member.guild.voice_client is not bot_voice_state
                or not bot_voice_state.is_connected()
                or not bot_voice_state.channel
                or len(bot_voice_state.channel.members) > 1
            ):
                return

        if len(bot_voice_state.channel.members) <= 1:
            session = guild_manager.get(member.guild.id)
            session.voice_client = bot_voice_state

            await session.disconnect()

            # Único momento em que a sessão e a fila do servidor são descartadas
            guild_manager.remove(member.guild.id)


async def setup(bot):
    await bot.add_cog(ExitWhenInactive(bot))
