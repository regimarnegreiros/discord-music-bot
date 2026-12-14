import discord
from discord.ext import commands
from config.colors import COLOR
from core.session import guild_manager
from providers.base import BaseProvider
from utils.connect_channel import connect_channel
from utils.send_embed import send_simple_embed

async def enqueue_and_play(
    ctx: commands.Context,
    provider: BaseProvider,
    query: str
) -> None:
    """Extrai metadados via provider, enfileira na GuildSession e inicia a reprodução se ocioso."""
    if not await connect_channel(ctx):
        return

    session = guild_manager.get(ctx.guild.id, ctx.channel)
    session.voice_client = ctx.voice_client

    # Rejeita links que não pertencem à plataforma selecionada antes de buscar como texto
    if query.startswith(('http://', 'https://')) and not provider.matches(query):
        await send_simple_embed(ctx, 'Este link não é válido!', discord.Color.red())
        return

    async with ctx.typing():
        try:
            songs = await provider.extract(query, ctx.author)
        except Exception as e:
            print(f'Erro ao buscar músicas ({provider.name}): {e}')
            await send_simple_embed(ctx, 'Erro ao buscar a música. Tente novamente.', discord.Color.red())
            return

        if not songs:
            await send_simple_embed(
                ctx,
                f'Nenhuma música encontrada para: **{query}**',
                discord.Color.red()
            )
            return

        session.queue.add(songs)

        for song in songs:
            print(f'{COLOR["GREEN"]}Adicionado à fila: {COLOR["RESET"]}{song.title}')

        if len(songs) == 1:
            song = songs[0]
            details = f'**{song.title}** por **{song.author}**' if song.author and song.author != 'Desconhecido' else f'**{song.title}**'
            message = f'Adicionado à fila: {details}'
        else:
            message = f'Adicionadas **{len(songs)} músicas** à fila!'

        await send_simple_embed(ctx, message, provider.color)

    if not session.is_busy:
        await session.play_next(ctx.channel)
    else:
        session.refresh_preloads()
