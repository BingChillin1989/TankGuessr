import json
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

import database
from tanks import cached_tanks, load_tanks

class Scores(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="leaderboard", description="Show the top players in this server")
    @app_commands.guild_only()
    async def leaderboard(self, interaction: discord.Interaction):
        rows = database.get_leaderboard(interaction.guild_id, limit=10)
        if not rows:
            await interaction.response.send_message(
                "No scores yet. Start a round with `/tank`!"
            )
            return

        medals = ["🥇", "🥈", "🥉"]
        lines = []
        for i, (user_id, points, wins) in enumerate(rows):
            place = medals[i] if i < 3 else f"**{i + 1}.**"
            lines.append(f"{place} <@{user_id}> — **{points:,}** points ({wins} wins)")

        embed = discord.Embed(
            title="Leaderboard",
            description="\n".join(lines),
            color=discord.Color.gold(),
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="profile", description="Show a player's stats")
    @app_commands.describe(user="Whose profile to show (leave empty for yourself)")
    @app_commands.guild_only()
    async def profile(self, interaction: discord.Interaction,
                      user: Optional[discord.Member] = None):
        user = user or interaction.user

        data = database.get_profile(interaction.guild_id, user.id)
        if data is None:
            who = "You haven't" if user == interaction.user else f"{user.display_name} hasn't"
            await interaction.response.send_message(
                f"{who} won any rounds yet. Start one with `/tank`!",
                ephemeral=True,
            )
            return

        await interaction.response.defer()   # buys 15 minutes instead of 3 seconds

        try:
            all_names = {t["name"] for t in cached_tanks()}
            guessed = len(data["guessed_tanks"] & all_names)
            tanks_text = f"{guessed} / {len(all_names)}"
        except (FileNotFoundError, json.JSONDecodeError):
            tanks_text = "–"

        fastest = f"{data['best_time']:.1f} s" if data["best_time"] is not None else "–"
        average = f"{data['avg_time']:.1f} s" if data["avg_time"] is not None else "–"

        embed = discord.Embed(
            title=f"{user.display_name}'s profile",
            color=discord.Color.blurple(),
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        embed.add_field(name="Total score", value=f"{data['points']:,}")
        embed.add_field(name="Correct guesses", value=f"{data['wins']:,}")
        embed.add_field(
            name="Leaderboard rank",
            value=f"#{data['rank']} of {data['total_players']}",
        )
        embed.add_field(
            name="Average points per guess",
            value=f"{data['points'] / data['wins']:.1f}",
        )
        embed.add_field(
            name="Stats",
            value=(
                f"Fastest guess: **{fastest}**\n"
                f"Average guess time: **{average}**\n"
                f"Tanks guessed: **{tanks_text}**"
            ),
            inline=False,
        )

        await interaction.followup.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Scores(bot))