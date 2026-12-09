import discord
from discord.ext import commands
from utils.send_embed import send_simple_embed

async def connect_channel(ctx: commands.Context) -> bool:
    voice_channel = ctx.author.voice.channel if ctx.author.voice else None

    if not voice_channel:
        await send_simple_embed(
            ctx,
            'Você precisa estar em um canal de voz para usar este comando!',
            discord.Color.red()
        )
        return False

    if not ctx.voice_client:
        await voice_channel.connect()

    return True
