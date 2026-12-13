import asyncio
import json

import discord
from discord import app_commands
from discord.ext import commands

import database
from tanks import cached_tanks

PER_PAGE = 30


class ListView(discord.ui.View):
    """Page buttons for the list. They disappear after 60 seconds without use."""

    def __init__(self, title: str, lines: list[str],
                 owner_id: int, interaction: discord.Interaction):
        super().__init__(timeout=60)
        self.title = title
        self.pages = [lines[i:i + PER_PAGE] for i in range(0, len(lines), PER_PAGE)]
        self.total = len(lines)
        self.owner_id = owner_id
        self.interaction = interaction
        self.index = 0

    def build_embed(self) -> discord.Embed:
        embed = discord.Embed(title=self.title, color=discord.Color.blurple())

        page = self.pages[self.index]
        half = PER_PAGE // 2
        # "\u200b" is an invisible character, since field names can't be empty
        embed.add_field(name="\u200b", value="\n".join(page[:half]), inline=True)
        if len(page) > half:
            embed.add_field(name="\u200b", value="\n".join(page[half:]), inline=True)

        embed.set_footer(
            text=f"Page {self.index + 1} / {len(self.pages)} • {self.total} tanks"
        )
        return embed

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Only the person who ran `/tanklist` can change pages. Run your own!",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(emoji="◀️", style=discord.ButtonStyle.secondary)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.index = (self.index - 1) % len(self.pages)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(emoji="▶️", style=discord.ButtonStyle.secondary)
    async def forward(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.index = (self.index + 1) % len(self.pages)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_timeout(self):
        try:
            await self.interaction.edit_original_response(view=None)
        except discord.HTTPException:
            pass


class TankList(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="tanklist", description="List all tanks with their stats")
    @app_commands.describe(show="What to show next to each tank (default: guess rate)")
    @app_commands.choices(show=[
        app_commands.Choice(name="Correct guess rate", value="rate"),
        app_commands.Choice(name="Total images", value="images"),
    ])
    @app_commands.guild_only()
    @app_commands.checks.cooldown(1, 4.0, key=lambda i: (i.guild_id, i.user.id))
    async def tanklist(self, interaction: discord.Interaction, show: str = "rate"):
        await interaction.response.defer()   # answer Discord first

        try:
            tanks = await asyncio.to_thread(cached_tanks)   # don't block the bot
        except (FileNotFoundError, json.JSONDecodeError):
            await interaction.followup.send("Couldn't read the tank list.", ephemeral=True)
            return
        if not tanks:
            await interaction.followup.send("No tanks with valid images found.", ephemeral=True)
            return

        stats = database.get_all_tank_stats(interaction.guild_id)

        # (name, image count, appearances, correct)
        rows = []
        for t in tanks:
            appearances, correct = stats.get(t["name"], (0, 0))
            rows.append((t["name"], len(set(t["images"])), appearances, correct))

        if show == "images":
            title = "Tanks by number of images"
            rows.sort(key=lambda r: (-r[1], r[0].casefold()))
            details = [f"(**{r[1]}**)" for r in rows]
        else:
            title = "Tanks by correct guess rate"
            # Tanks with data first (highest rate first), "no data" tanks last
            rows.sort(key=lambda r: (
                r[2] == 0,                       # False (has data) sorts before True
                -(r[3] / r[2]) if r[2] else 0,   # biggest percent first
                -r[2],                           # more rounds first on a tie
                r[0].casefold(),
            ))
            details = [
                f"**{r[3] / r[2]:.0%}** ({r[3]}/{r[2]})" if r[2] else "No data"
                for r in rows
            ]

        lines = [
            f"**{i}.** {discord.utils.escape_markdown(row[0])} {detail}"
            for i, (row, detail) in enumerate(zip(rows, details), start=1)
        ]

        view = ListView(title, lines, interaction.user.id, interaction)
        kwargs = dict(embed=view.build_embed())
        if len(view.pages) > 1:      # no buttons needed for a single page
            kwargs["view"] = view
        await interaction.followup.send(**kwargs)


async def setup(bot):
    await bot.add_cog(TankList(bot))