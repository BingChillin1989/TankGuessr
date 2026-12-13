import asyncio
import json

import discord
from discord import app_commands
from discord.ext import commands

import database
from blur import make_pixelated
from config import IMAGE_DIR
from tanks import as_list, is_correct_guess, normalize, cached_tanks


def shorten(text: str, limit: int = 1000) -> str:
    """Embed fields hold at most 1024 characters."""
    return text if len(text) <= limit else text[:limit - 1] + "…"


class InspectView(discord.ui.View):
    """The embed's ◀ ▶ buttons. They disappear after 60 seconds of no use."""

    def __init__(self, tank: dict, rate_text: str,
                 owner_id: int, interaction: discord.Interaction):
        super().__init__(timeout=60)
        self.tank = tank
        self.rate_text = rate_text
        self.owner_id = owner_id
        self.interaction = interaction   # used to remove the buttons later
        self.images = tank["images"]
        self.index = 0

    # ----- building the page -----

    def build_embed(self) -> discord.Embed:
        t = self.tank
        aliases = ", ".join(discord.utils.escape_markdown(a) for a in t.get("aliases", [])) or "None"

        embed = discord.Embed(title=t["name"], color=discord.Color.blurple())
        embed.add_field(name="Nation", value=" / ".join(as_list(t.get("nation"))) or "Unknown")
        embed.add_field(name="Era", value=" / ".join(as_list(t.get("era"))) or "Unknown")
        embed.add_field(name="Type", value=", ".join(as_list(t.get("type"))) or "Unknown")
        embed.add_field(name="Guess rate", value=self.rate_text, inline=False)
        embed.add_field(name="Aliases", value=shorten(aliases), inline=False)
        embed.set_image(url=f"attachment://tank_{self.index}.png")
        embed.set_footer(text=f"Image {self.index + 1} / {len(self.images)}")
        return embed

    async def build_file(self) -> discord.File:
        path = IMAGE_DIR / self.images[self.index]
        # make_pixelated with 0 blocks = full image, scaled to a sensible size
        buffer = await asyncio.to_thread(make_pixelated, path, 0)
        return discord.File(buffer, filename=f"tank_{self.index}.png")

    async def turn_page(self, interaction: discord.Interaction, step: int):
        self.index = (self.index + step) % len(self.images)
        file = await self.build_file()
        await interaction.response.edit_message(
            embed=self.build_embed(), attachments=[file], view=self
        )

    # ----- buttons and timeout -----

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Only the person who ran `/inspect` can scroll. Run your own!",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(emoji="◀️", style=discord.ButtonStyle.secondary)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.turn_page(interaction, -1)

    @discord.ui.button(emoji="▶️", style=discord.ButtonStyle.secondary)
    async def forward(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.turn_page(interaction, +1)

    async def on_timeout(self):
        try:
            await self.interaction.edit_original_response(view=None)  # remove buttons
        except discord.HTTPException:
            pass


class Inspect(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="inspect", description="Look up a tank's info and photos")
    @app_commands.describe(tank="Tank name or alias")
    @app_commands.guild_only()
    @app_commands.checks.cooldown(1, 4.0, key=lambda i: (i.guild_id, i.user.id))
    async def inspect(self, interaction: discord.Interaction, tank: str):
        # Otherwise players could look up the photos to cheat in a running round
        if interaction.channel_id in self.bot.games:
            await interaction.response.send_message(
                "Finish the current round before using `/inspect` here.",
                ephemeral=True,
            )
            return

        try:
            tanks = cached_tanks()
        except (FileNotFoundError, json.JSONDecodeError):
            await interaction.response.send_message(
                "Couldn't read the tank list.", ephemeral=True
            )
            return

        match = next((t for t in tanks if is_correct_guess(tank, t)), None)
        if match is None:
            await interaction.response.send_message(
                f"No tank found for `{tank}`. Pick one from the suggestions "
                "while typing.",
                ephemeral=True,
            )
            return

        await interaction.response.defer()

        appearances, correct = database.get_tank_stats(interaction.guild_id, match["name"])
        if appearances:
            rate_text = f"**{correct / appearances:.0%}** ({correct} correct / {appearances} rounds)"
        else:
            rate_text = "No rounds played yet"

        view = InspectView(match, rate_text, interaction.user.id, interaction)
        kwargs = dict(embed=view.build_embed(), file=await view.build_file())
        if len(view.images) > 1:      # no arrows needed for a single image
            kwargs["view"] = view
        await interaction.followup.send(**kwargs)

    @inspect.autocomplete("tank")
    async def tank_autocomplete(self, interaction: discord.Interaction, current: str):
        try:
            tanks = cached_tanks()
        except (FileNotFoundError, json.JSONDecodeError):
            return []
        wanted = normalize(current)
        names = sorted(
            t["name"] for t in tanks
            if wanted in normalize(t["name"])
            or any(wanted in normalize(a) for a in t.get("aliases", []))
        )
        return [app_commands.Choice(name=n[:100], value=n[:100]) for n in names[:25]]


async def setup(bot):
    await bot.add_cog(Inspect(bot))