import discord


class RevealView(discord.ui.View):
    """Only the buttons. Every click is passed on to the session."""

    def __init__(self, session):
        super().__init__(timeout=None)  # the session runs its own timer
        self.session = session
        self.update_autoplay_button(session.autoplay_on)

    def update_autoplay_button(self, on: bool):
        """Autoplay is grey; while it's running it's a red Stop button."""
        if on:
            self.autoplay_button.label = "Stop Autoplay"
            self.autoplay_button.style = discord.ButtonStyle.danger
        else:
            self.autoplay_button.label = "Autoplay"
            self.autoplay_button.style = discord.ButtonStyle.secondary

    @discord.ui.button(label="Clearer", style=discord.ButtonStyle.primary)
    async def clearer(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.session.advance(interaction)

    @discord.ui.button(label="Reveal", style=discord.ButtonStyle.success)
    async def reveal(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.session.reveal(interaction)

    @discord.ui.button(label="Autoplay", style=discord.ButtonStyle.secondary)
    async def autoplay_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.session.toggle_autoplay(interaction)

    async def on_error(self, interaction: discord.Interaction, error: Exception, item):
        await super().on_error(interaction, error, item)  # logs it in the terminal
        text = "Something went wrong with that button."
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await interaction.response.send_message(text, ephemeral=True)