import discord

from app.discord.config import BRAILLE_SPACE, THIN_SPACE


class SettingsView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        pad = BRAILLE_SPACE
        self.add_item(discord.ui.Button(label=f"{THIN_SPACE*3}⚙️BUY{THIN_SPACE*3}", custom_id="set_default_buy", style=discord.ButtonStyle.primary, row=0))
        self.add_item(discord.ui.Button(label=f"{THIN_SPACE}⚙️SELL{THIN_SPACE}", custom_id="set_default_sell", style=discord.ButtonStyle.primary, row=0))
        self.add_item(discord.ui.Button(label=f"⚙️SLIPPAGE", custom_id="set_default_slippage", style=discord.ButtonStyle.primary,row=0))
        self.add_item(discord.ui.Button(label=f"{pad*6}{THIN_SPACE}🗂HOLDINGS{THIN_SPACE}{pad*6}", custom_id="holdings", style=discord.ButtonStyle.secondary, row=1))
        #self.add_item(discord.ui.Button(label=f"{pad*6}{THIN_SPACE}📋LIMITS{THIN_SPACE}{pad*7}", custom_id="show_all_limits", style=discord.ButtonStyle.secondary, row=1))
        self.add_item(discord.ui.Button(label=f"{pad*6}{THIN_SPACE}💸WITHDRAW{THIN_SPACE}{pad*6}", custom_id="withdraw_menu", style=discord.ButtonStyle.secondary, row=2))
        self.add_item(discord.ui.Button(label=f"{pad*6}{THIN_SPACE}🤖AFK SETTINGS{THIN_SPACE}{pad*6}", custom_id="afk_settings", style=discord.ButtonStyle.secondary, row=2))
        self.add_item(discord.ui.Button(label=f"{pad*7}{THIN_SPACE*3}⬇️EXPORT WALLET{THIN_SPACE*3}{pad*7}", custom_id="export_private_key", style=discord.ButtonStyle.secondary, row=3))
        self.add_item(discord.ui.Button(label=f"{pad*10}{THIN_SPACE}REFRESH🔄{THIN_SPACE*2}{pad*10}", custom_id="refresh_balance", style=discord.ButtonStyle.secondary, row=4))