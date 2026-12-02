import discord


class RevealView(discord.ui.View):
    """Only the buttons. Every click is passed on to the session."""

    def __init__(self, session):
        super().__init__(timeout=None)  # the session runs its own timer
        self.session = session

    @discord.ui.button(label="Clearer", style=discord.ButtonStyle.primary)
    async def clearer(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.session.advance(interaction)

    @discord.ui.button(label="Reveal", style=discord.ButtonStyle.success)
    async def reveal(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.session.reveal(interaction)

    async def on_error(self, interaction: discord.Interaction, error: Exception, item):
        await super().on_error(interaction, error, item)  # logs it in the terminal
        text = "Something went wrong with that button."
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await interaction.response.send_message(text, ephemeral=True)