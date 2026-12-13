import discord
from discord.ext import commands


class Admin(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    @commands.is_owner()
    async def sync(self, ctx: commands.Context, scope: str = "global"):
        """@Bot sync | @Bot sync guild | @Bot sync clear"""
        if scope == "guild":      # instant, this server only (for testing)
            self.bot.tree.copy_global_to(guild=ctx.guild)
            synced = await self.bot.tree.sync(guild=ctx.guild)
        elif scope == "clear":    # remove this server's guild-only copies
            self.bot.tree.clear_commands(guild=ctx.guild)
            await self.bot.tree.sync(guild=ctx.guild)
            synced = []
        else:                     # global, for every server
            synced = await self.bot.tree.sync()
        await ctx.send(f"Synced {len(synced)} command(s) ({scope}).")


async def setup(bot):
    await bot.add_cog(Admin(bot))