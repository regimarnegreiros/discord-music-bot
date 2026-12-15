import discord
from discord.ext import commands
import os
import asyncio
import signal
from pathlib import Path
from dotenv import load_dotenv
from config.settings import PREFIX
from core.session import guild_manager
from utils.ytdlp import terminate_all as terminate_ytdlp


## Configuração do bot:
load_dotenv()
TOKEN = os.getenv('TOKEN')
permissions = discord.Intents.default()
permissions.message_content = True
permissions.members = True
permissions.voice_states = True
bot = commands.Bot(command_prefix=PREFIX, intents=permissions)

async def load_cogs():
    for path in sorted(Path('cogs').rglob('*.py')):
        if path.name.startswith('_'):
            continue

        module = '.'.join(path.with_suffix('').parts)
        if module in bot.extensions:
            continue

        try:
            await bot.load_extension(module)
        except Exception as e:
            print(f'Erro ao carregar cog {module}: {e}')


## Comandos gerais:
@bot.hybrid_command(description="Responde o usuário com pong.")
async def ping(ctx: commands.Context):
    await ctx.send("Pong 🏓")


## Ao ligar:
@bot.event
async def on_ready():
    await load_cogs()
    await bot.tree.sync()
    await bot.change_presence(
        status=discord.Status.do_not_disturb, 
        activity=discord.Streaming(name=f"{PREFIX}help", url="https://www.youtube.com/watch?v=SECVGN4Bsgg")
    )
    print(f'Conectado como {bot.user} (ID: {bot.user.id})')


async def main():
    if not TOKEN:
        print("\n❌ ERRO: A variável TOKEN não foi encontrada no arquivo .env.")
        print("Configure seu token do Discord no arquivo .env e reinicie o container.\n")
        await asyncio.sleep(60)
        return

    shutdown_task: asyncio.Task | None = None

    async def shutdown(sig_name: str) -> None:
        print(f'Sinal {sig_name} recebido. Encerrando o bot de forma segura...')
        await guild_manager.disconnect_all()
        await terminate_ytdlp()

        for vc in list(bot.voice_clients):
            if vc.is_connected():
                await vc.disconnect(force=True)

        if not bot.is_closed():
            await bot.close()

    def trigger_shutdown(sig_name: str) -> None:
        nonlocal shutdown_task
        if shutdown_task is None:
            shutdown_task = asyncio.create_task(shutdown(sig_name))

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, trigger_shutdown, sig.name)
        except NotImplementedError:
            pass

    try:
        async with bot:
            await bot.start(TOKEN)

        if shutdown_task is not None:
            await shutdown_task
    except discord.errors.LoginFailure:
        print("\n" + "=" * 65)
        print("❌ [ERRO DE AUTENTICAÇÃO] O TOKEN do Discord é inválido ou expirou!")
        print("A API do Discord rejeitou a conexão com erro 401: Unauthorized.")
        print("\nPara corrigir:")
        print(" 1. Acesse https://discord.com/developers/applications")
        print(" 2. Selecione sua aplicação -> menu 'Bot' -> clique em 'Reset Token'")
        print(" 3. Copie o novo token e cole no arquivo .env:")
        print("    TOKEN=seu_novo_token_aqui")
        print(" 4. Reinicie o container com: docker compose restart")
        print("=" * 65 + "\n")
        await asyncio.sleep(60)
    except Exception as e:
        print(f"\n❌ [ERRO INESPERADO AO INICIAR O BOT]: {e}\n")
        await asyncio.sleep(60)

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass