import discord
from discord.ext import commands
from core.session import guild_manager
from models.song import Song
from utils.send_embed import send_simple_embed

class QueueView(discord.ui.View):
    def __init__(self, ctx: commands.Context, queue: list[Song]):
        super().__init__(timeout=60)
        self.ctx = ctx
        self.queue = queue
        self.page = 0
        self.items_per_page = 10

        self.update_buttons()

    @property
    def max_page(self) -> int:
        """Retorna o índice da última página com base no tamanho atual da fila."""
        return max(0, (len(self.queue) - 1) // self.items_per_page)

    def update_buttons(self) -> None:
        """Habilita ou desabilita os botões de paginação conforme a página atual."""
        at_start = self.page <= 0
        at_end = self.page >= self.max_page

        self.first_page.disabled = at_start
        self.previous_page.disabled = at_start
        self.next_page.disabled = at_end
        self.last_page.disabled = at_end

    async def send_queue_page(self) -> None:
        if not self.queue:
            embed = discord.Embed(
                description='A fila de músicas está vazia. Adicione algumas músicas para ver a lista!',
                color=discord.Color.blue()
            )

            if hasattr(self, 'message'):
                await self.message.edit(content=None, embed=embed, view=None)
            else:
                self.message = await self.ctx.send(embed=embed, silent=True)
            return

        start = self.page * self.items_per_page
        end = start + self.items_per_page
        queue_list = '\n'.join(
            f'{idx + 1}. {song.title}'
            for idx, song in enumerate(self.queue[start:end], start=start)
        )

        remaining_songs = len(self.queue) - end
        content = f'```{queue_list}```'

        if remaining_songs > 0:
            content += f'```\n...e mais {remaining_songs} músicas na fila.```'

        if not hasattr(self, 'message'):
            self.message = await self.ctx.send(content=content, view=self, silent=True)
        else:
            await self.message.edit(content=content, embed=None, view=self)

    async def _go_to_page(self, interaction: discord.Interaction, target_page: int) -> None:
        """Atualiza a página respeitando os limites da fila e redesenha a mensagem."""
        self.page = max(0, min(target_page, self.max_page))
        self.update_buttons()

        await self.send_queue_page()
        await interaction.response.defer()

    @discord.ui.button(label='<<', style=discord.ButtonStyle.blurple)
    async def first_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._go_to_page(interaction, 0)

    @discord.ui.button(label='<', style=discord.ButtonStyle.gray)
    async def previous_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._go_to_page(interaction, self.page - 1)

    @discord.ui.button(label='>', style=discord.ButtonStyle.gray)
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._go_to_page(interaction, self.page + 1)

    @discord.ui.button(label='>>', style=discord.ButtonStyle.blurple)
    async def last_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._go_to_page(interaction, self.max_page)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user == self.ctx.author

    async def on_timeout(self) -> None:
        for item in self.children:
            item.disabled = True

        if not hasattr(self, 'message'):
            return

        embed = discord.Embed(
            description='Tempo esgotado! Utilize o comando novamente para ver a fila.',
            color=discord.Color.blue()
        )

        try:
            await self.message.edit(content=None, embed=embed, view=None)
        except discord.HTTPException:
            pass


class Queue(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(aliases=['fila', 'q'], description="Mostra a fila de músicas.")
    async def queue(self, ctx: commands.Context):
        session = guild_manager.get(ctx.guild.id, ctx.channel)

        if not session.queue.upcoming:
            await send_simple_embed(
                ctx,
                'A fila de músicas está vazia. Adicione algumas músicas para ver a lista!',
                discord.Color.blue()
            )
            return

        view = QueueView(ctx, session.queue.upcoming)
        await view.send_queue_page()


async def setup(bot):
    await bot.add_cog(Queue(bot))
