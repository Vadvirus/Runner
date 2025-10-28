import discord
from app.db import fetch_one, fetch_all, execute_query
from app.discord.config import BRAILLE_SPACE


def parse_market_cap_input(value_str: str) -> float:
    """
    Parse market cap input with support for K, M, B suffixes.
    Examples:
        "10B" or "10b" -> 10,000,000,000
        "10M" or "10m" -> 10,000,000
        "10K" or "10k" -> 10,000
        "10" -> 10,000,000 (assumes millions for backwards compatibility)
    """
    if not value_str or not value_str.strip():
        return None
    
    value_str = value_str.strip().upper()
    
    try:
        # Check for suffix
        if value_str.endswith('B'):
            return float(value_str[:-1]) * 1_000_000_000
        elif value_str.endswith('M'):
            return float(value_str[:-1]) * 1_000_000
        elif value_str.endswith('K'):
            return float(value_str[:-1]) * 1_000
        else:
            # No suffix, assume millions (backwards compatibility)
            return float(value_str) * 1_000_000
    except ValueError:
        raise ValueError(f"Invalid market cap format: {value_str}")


# Format display values
def format_mcap(value):
    if value is None:
        return 'Not set'
    elif value >= 1_000_000_000:
        return f'{value/1_000_000_000:.1f}B'
    elif value >= 1_000_000:
        return f'{value/1_000_000:.1f}M'
    elif value >= 1_000:
        return f'{value/1_000:.1f}K'
    else:
        return f'${value:,.0f}'


class AFKDMSettingsView(discord.ui.View):
    """Simplified AFK settings view for DM context with specific channel"""
    def __init__(self, user_id: int, guild_id: int, channel_id: int, afk_mode_id: int = None):
        super().__init__(timeout=300)  # 5 minute timeout
        self.user_id = user_id
        self.guild_id = guild_id
        self.channel_id = channel_id
        self.afk_mode_id = afk_mode_id

    @discord.ui.button(label="⚙️ Configure This Channel", style=discord.ButtonStyle.primary, row=0, custom_id="afk_dm_configure_channel")
    async def configure_channel(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Open settings menu for the specific channel"""
        # Fetch the AFK mode for this specific channel
        if self.afk_mode_id:
            afk_mode_raw = await fetch_one(
                "SELECT * FROM afk_mode WHERE id = ?",
                (self.afk_mode_id,)
            )
        else:
            afk_mode_raw = await fetch_one(
                "SELECT * FROM afk_mode WHERE user_id = ? AND guild_id = ? AND channel_id = ? AND is_active = 1",
                (self.user_id, self.guild_id, self.channel_id)
            )
        
        if not afk_mode_raw:
            await interaction.response.send_message(
                f"❌ **No AFK mode found for <#{self.channel_id}>**\n\n"
                "The AFK mode may have been disabled or removed.",
                ephemeral=True
            )
            return
        
        # Convert to dict
        afk_mode = dict(afk_mode_raw)
        
        # Open settings menu directly for this channel
        settings_menu = AFKLocalSettingsMenuView(afk_mode, interaction.guild)
        await interaction.response.send_message(
            f"⚙️ **Configure AFK Channel <#{self.channel_id}>**\n\n"
            f"Select a settings category:",
            view=settings_menu,
            ephemeral=True
        )

    @discord.ui.button(label="🔧 Global Settings", style=discord.ButtonStyle.secondary, row=0, custom_id="afk_dm_global_settings")
    async def global_settings(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Open menu for global AFK settings"""
        settings_menu = AFKGlobalSettingsMenuView(self.user_id, self.guild_id)
        await interaction.response.send_message(
            "🔧 **Global AFK Settings**\n\n"
            "These settings will apply to all new AFK channels.\n"
            "Select a settings category:",
            view=settings_menu,
            ephemeral=True
        )

    @discord.ui.button(label="📊 View Settings", style=discord.ButtonStyle.secondary, row=1, custom_id="afk_dm_view_settings")
    async def view_settings(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Show current AFK settings for this channel"""
        try:
            await interaction.response.defer(ephemeral=True)
            
            # Fetch the AFK mode for this specific channel
            if self.afk_mode_id:
                afk_mode_raw = await fetch_one(
                    "SELECT * FROM afk_mode WHERE id = ?",
                    (self.afk_mode_id,)
                )
            else:
                afk_mode_raw = await fetch_one(
                    "SELECT * FROM afk_mode WHERE user_id = ? AND guild_id = ? AND channel_id = ? AND is_active = 1",
                    (self.user_id, self.guild_id, self.channel_id)
                )
            
            if not afk_mode_raw:
                await interaction.followup.send(
                    f"❌ **No AFK mode found for <#{self.channel_id}>**",
                    ephemeral=True
                )
                return
            
            afk_mode = dict(afk_mode_raw)
            
            # Build settings display
            min_mcap = afk_mode.get('min_market_cap')
            max_mcap = afk_mode.get('max_market_cap')
            slippage = afk_mode.get('slippage')
            tip = afk_mode.get('tip')
            volume_24h = afk_mode.get('volume_24h')
            min_top_holder_value = afk_mode.get('min_top_holder_value')
            min_migr_rate = afk_mode.get('min_migr_rate')
            
            settings_lines = [
                f"**AFK Settings for <#{self.channel_id}>**\n",
                "**🔧 Basics:**",
                f"• Buy Amount: {afk_mode.get('buy_amount', 0.1)} SOL",
                f"• Min MCAP: {min_mcap/1_000_000:.1f}M" if min_mcap else "• Min MCAP: Not set",
                f"• Max MCAP: {max_mcap/1_000_000:.1f}M" if max_mcap else "• Max MCAP: Not set",
                f"• Slippage: {slippage}%" if slippage else "• Slippage: Not set",
                f"• Tip: {tip} SOL" if tip else "• Tip: Not set",
                "",
                
                "**📈 Activity:**",
                f"• Min Volume: ${volume_24h:,.0f}" if volume_24h else "• Min Volume: Not set",
                f"• Min Transactions: {afk_mode.get('min_transactions') or 'Not set'}",
                f"• Min Holders: {afk_mode.get('min_holders') or 'Not set'}",
                "",
                
                "**🔄 Multiple Buys:**",
                f"• Allow Multiple: {'YES ✅' if afk_mode.get('allow_multiple_buys') else 'NO'}",
                f"• Max Buys: {afk_mode.get('max_multiple_buys', 3)}",
                "",
                
                "**👥 Top Holders:**",
                f"• Max TOP 1: {afk_mode.get('max_top1_holder_pct')}%" if afk_mode.get('max_top1_holder_pct') else "• Max TOP 1: Not set",
                f"• Max TOP 3: {afk_mode.get('max_top3_holders_pct')}%" if afk_mode.get('max_top3_holders_pct') else "• Max TOP 3: Not set",
                f"• Max TOP 10: {afk_mode.get('max_top10_holders_pct')}%" if afk_mode.get('max_top10_holders_pct') else "• Max TOP 10: Not set",
                f"• Max TOP 30: {afk_mode.get('max_top30_holders_pct')}%" if afk_mode.get('max_top30_holders_pct') else "• Max TOP 30: Not set",
                "",
                
                "**🧠 SMARTS:**",
                f"• Min Smart Score: {afk_mode.get('min_smartscore') or 'Not set'}",
                f"• Min Top Holder Value: ${min_top_holder_value:,.0f}" if min_top_holder_value else "• Min Top Holder Value: Not set",
                f"• Min KOLs: {afk_mode.get('min_kols') or 'Not set'}",
                "",
                
                "**🔧 DEV:**",
                f"• Min Migr Rate: {min_migr_rate}%" if min_migr_rate else "• Min Migr Rate: Not set",
                f"• Dev Bundle: {'YES ✅' if afk_mode.get('allow_dev_bundle') else 'NO'}",
                f"• Livestream: {'YES ✅' if afk_mode.get('require_lifestream') else 'NO'}",
                f"• Min Viewers: {afk_mode.get('min_lifestream_viewers') or 'Not set'}",
            ]
            
            await interaction.followup.send(
                "\n".join(settings_lines),
                ephemeral=True
            )
        except Exception as e:
            print(f"Error in view_settings button: {e}")
            try:
                await interaction.followup.send(
                    "❌ An error occurred while loading settings. Please try again.",
                    ephemeral=True
                )
            except:
                pass


class AFKSettingsView(discord.ui.View):
    def __init__(self, user_id: int, guild_id: int):
        super().__init__(timeout=300)  # 5 minute timeout
        self.user_id = user_id
        self.guild_id = guild_id

    @discord.ui.button(label="⚙️ Configure AFK Channel", style=discord.ButtonStyle.primary, row=0, custom_id="afk_configure_channel")
    async def configure_channel(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Open menu to configure specific AFK channel settings"""
        # Get user's active AFK modes in this guild
        afk_modes_raw = await fetch_all(
            "SELECT * FROM afk_mode WHERE user_id = ? AND guild_id = ? AND is_active = 1",
            (self.user_id, self.guild_id)
        )
        # Convert sqlite3.Row objects to dicts
        afk_modes = [dict(row) for row in afk_modes_raw]
        
        if not afk_modes:
            await interaction.response.send_message(
                "❌ **No active AFK modes found**\n\n"
                "Use `/afk <channel_id>` to set up AFK mode first.",
                ephemeral=True
            )
            return
        
        # If only one AFK mode, open settings menu directly
        if len(afk_modes) == 1:
            settings_menu = AFKLocalSettingsMenuView(afk_modes[0], interaction.guild)
            await interaction.response.send_message(
                f"⚙️ **Configure AFK Channel <#{afk_modes[0]['channel_id']}>**\n\n"
                f"Select a settings category:",
                view=settings_menu,
                ephemeral=True
            )
        else:
            # Show channel selection if multiple
            select_view = AFKChannelSelectView(afk_modes, interaction.guild)
            await interaction.response.send_message(
                "📋 **Select AFK channel to configure:**",
                view=select_view,
                ephemeral=True
            )

    @discord.ui.button(label="🔧 Global AFK Settings", style=discord.ButtonStyle.secondary, row=0, custom_id="afk_global_settings")
    async def global_settings(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Open menu for global AFK settings (applied to new AFK modes)"""
        # Open global settings menu
        settings_menu = AFKGlobalSettingsMenuView(self.user_id, self.guild_id)
        await interaction.response.send_message(
            "🔧 **Global AFK Settings**\n\n"
            "These settings will apply to all new AFK channels.\n"
            "Select a settings category:",
            view=settings_menu,
            ephemeral=True
        )

    @discord.ui.button(label="📊 View All Settings", style=discord.ButtonStyle.secondary, row=1, custom_id="afk_view_settings")
    async def view_settings(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Show current AFK settings for all channels"""
        try:
            await interaction.response.defer(ephemeral=True)
            from app.discord.handlers import show_afk_status
            await show_afk_status(interaction, from_button=True)
        except Exception as e:
            print(f"Error in view_settings button: {e}")
            try:
                await interaction.followup.send(
                    "❌ An error occurred while loading your settings. Please try again.",
                    ephemeral=True
                )
            except:
                pass


class AFKChannelSelectView(discord.ui.View):
    def __init__(self, afk_modes: list, guild: discord.Guild):
        super().__init__(timeout=300)
        self.afk_modes = afk_modes
        
        # Create select menu for channels
        options = []
        for mode in afk_modes[:25]:  # Discord limit of 25 options
            # Get real channel name
            channel = guild.get_channel(mode['channel_id'])
            channel_name = channel.name if channel else f"Unknown Channel ({mode['channel_id']})"
            
            profit_threshold = mode['profit_threshold'] if mode['profit_threshold'] is not None else None
            profit_threshold_text = f"Target: {profit_threshold:.1f}%" if profit_threshold else "No target"
            options.append(discord.SelectOption(
                label=f"#{channel_name} - {mode['buy_amount']} SOL",
                description=f"Market cap: {mode['max_market_cap'] if mode['max_market_cap'] else 'No limit'} | {profit_threshold_text}",
                value=str(mode['id'])
            ))
        
        select = discord.ui.Select(
            placeholder="Choose an AFK channel to configure...",
            options=options,
            row=0,
            custom_id="afk_channel_selector"
        )
        select.callback = self.channel_selected
        self.add_item(select)

    async def channel_selected(self, interaction: discord.Interaction):
        afk_id = int(interaction.data['values'][0])
        afk_mode = next((mode for mode in self.afk_modes if mode['id'] == afk_id), None)
        
        if afk_mode:
            settings_menu = AFKLocalSettingsMenuView(afk_mode, interaction.guild)
            await interaction.response.send_message(
                f"⚙️ **Configure AFK Channel <#{afk_mode['channel_id']}>**\n\n"
                f"Select a settings category:",
                view=settings_menu,
                ephemeral=True
            )
        else:
            await interaction.response.send_message("❌ AFK mode not found.", ephemeral=True)


class AFKLocalSettingsMenuView(discord.ui.View):
    """Menu view for local AFK channel settings categories"""
    def __init__(self, afk_mode: dict, guild: discord.Guild):
        super().__init__(timeout=300)
        self.afk_mode = afk_mode
        self.guild = guild
    
    @discord.ui.button(label="🔧 Basics", style=discord.ButtonStyle.primary, row=0, custom_id="local_basics")
    async def basics_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = AFKLocalBasicsModal(self.afk_mode)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🔧 Activity", style=discord.ButtonStyle.primary, row=0, custom_id="local_activity")
    async def activity_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = AFKLocalActivityModal(self.afk_mode)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🔧 Multiple buys", style=discord.ButtonStyle.primary, row=1, custom_id="local_multiple")
    async def multiple_buys_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = AFKLocalMultipleBuysModal(self.afk_mode)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🔧 Top Holders", style=discord.ButtonStyle.primary, row=1, custom_id="local_holders")
    async def top_holders_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = AFKLocalTopHoldersModal(self.afk_mode)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🔧 SMARTS", style=discord.ButtonStyle.primary, row=2, custom_id="local_smarts")
    async def smarts_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = AFKLocalSmartsModal(self.afk_mode)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🔧 DEV", style=discord.ButtonStyle.primary, row=2, custom_id="local_dev")
    async def dev_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = AFKLocalDevModal(self.afk_mode)
        await interaction.response.send_modal(modal)


class AFKGlobalSettingsMenuView(discord.ui.View):
    """Menu view for global AFK settings categories"""
    def __init__(self, user_id: int, guild_id: int):
        super().__init__(timeout=300)
        self.user_id = user_id
        self.guild_id = guild_id
    
    @discord.ui.button(label="🔧 Basics", style=discord.ButtonStyle.primary, row=0, custom_id="global_basics")
    async def basics_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = AFKGlobalBasicsModal(self.user_id, self.guild_id)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🔧 Activity", style=discord.ButtonStyle.primary, row=0, custom_id="global_activity")
    async def activity_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = AFKGlobalActivityModal(self.user_id, self.guild_id)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🔧 Multiple buys", style=discord.ButtonStyle.primary, row=1, custom_id="global_multiple")
    async def multiple_buys_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = AFKGlobalMultipleBuysModal(self.user_id, self.guild_id)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🔧 Top Holders", style=discord.ButtonStyle.primary, row=1, custom_id="global_holders")
    async def top_holders_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = AFKGlobalTopHoldersModal(self.user_id, self.guild_id)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🔧 SMARTS", style=discord.ButtonStyle.primary, row=2, custom_id="global_smarts")
    async def smarts_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = AFKGlobalSmartsModal(self.user_id, self.guild_id)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🔧 DEV", style=discord.ButtonStyle.primary, row=2, custom_id="global_dev")
    async def dev_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = AFKGlobalDevModal(self.user_id, self.guild_id)
        await interaction.response.send_modal(modal)


class AFKChannelSelectorView(discord.ui.View):
    """View for selecting channels to enable AFK mode on"""
    def __init__(self, user_id: int, guild: discord.Guild):
        super().__init__(timeout=300)
        self.user_id = user_id
        self.guild = guild
        
        # Get text channels from the guild (excluding voice channels, categories, etc.)
        text_channels = [channel for channel in guild.channels if isinstance(channel, discord.TextChannel)]
        
        # Create select menu for channels
        options = []
        
        # Add "All Channels" option first
        options.append(discord.SelectOption(
            label="🌐 All Channels",
            description="Enable AFK mode for all text channels in this server",
            value="all_channels"
        ))
        
        # Add individual channels (limit to 24 to account for "All Channels" option)
        for channel in text_channels[:24]:  # Discord limit of 25 options total
            options.append(discord.SelectOption(
                label=f"#{channel.name}",
                description=f"Enable AFK mode for #{channel.name}",
                value=str(channel.id)
            ))
        
        if len(options) == 1:  # Only "All Channels" option exists
            # If no text channels found, add a placeholder
            options.append(discord.SelectOption(
                label="No channels available",
                description="No text channels found in this server",
                value="none"
            ))
        
        select = discord.ui.Select(
            placeholder="Choose a channel to enable AFK mode...",
            options=options,
            row=0,
            custom_id="afk_channel_enable_selector"
        )
        select.callback = self.channel_selected
        self.add_item(select)

    async def channel_selected(self, interaction: discord.Interaction):
        channel_id_str = interaction.data['values'][0]
        
        if channel_id_str == "none":
            await interaction.response.send_message("❌ No channels available for AFK mode.", ephemeral=True)
            return
        
        if channel_id_str == "all_channels":
            # Handle "All Channels" selection
            await self.process_all_channels_selection(interaction)
            return
        
        try:
            channel_id = int(channel_id_str)
        except ValueError:
            await interaction.response.send_message("❌ Invalid channel ID.", ephemeral=True)
            return
        
        # Process the channel selection (similar to the old handle_afk_command logic)
        from app.discord.handlers import process_afk_channel_selection
        await process_afk_channel_selection(interaction, channel_id)
    
    async def process_all_channels_selection(self, interaction: discord.Interaction):
        """Process AFK mode setup for all text channels in the guild"""
        user_id = interaction.user.id
        guild_id = interaction.guild.id if interaction.guild else None
        
        if not guild_id:
            await interaction.response.send_message("❌ This command can only be used in a server.", ephemeral=True)
            return
        
        # Get all text channels from the guild
        text_channels = [channel for channel in interaction.guild.channels if isinstance(channel, discord.TextChannel)]
        
        if not text_channels:
            await interaction.response.send_message("❌ No text channels found in this server.", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        # Fetch global settings for this user
        from app.db import fetch_one, execute_query
        global_settings_raw = await fetch_one(
            "SELECT * FROM afk_global_settings WHERE user_id = ?",
            (user_id,)
        )
        
        # Convert to dict if exists
        global_settings = dict(global_settings_raw) if global_settings_raw else None
        
        # Use global settings as defaults, or fall back to hardcoded defaults
        if global_settings:
            buy_amount = global_settings.get('default_buy_amount') or 0.1
            min_market_cap = global_settings.get('default_min_market_cap')
            max_market_cap = global_settings.get('default_max_market_cap')
            slippage = global_settings.get('default_slippage')
            tip = global_settings.get('default_tip')
            volume_24h = global_settings.get('default_volume_24h')
            min_transactions = global_settings.get('default_min_transactions')
            min_holders = global_settings.get('default_min_holders')
            allow_multiple_buys = global_settings.get('default_allow_multiple_buys')
            max_multiple_buys = global_settings.get('default_max_multiple_buys')
            max_top1_holder_pct = global_settings.get('default_max_top1_holder_pct')
            max_top3_holders_pct = global_settings.get('default_max_top3_holders_pct')
            max_top10_holders_pct = global_settings.get('default_max_top10_holders_pct')
            max_top30_holders_pct = global_settings.get('default_max_top30_holders_pct')
            min_smartscore = global_settings.get('default_min_smartscore')
            min_top_holder_value = global_settings.get('default_min_top_holder_value')
            min_kols = global_settings.get('default_min_kols')
            min_migr_rate = global_settings.get('default_min_migr_rate')
            allow_dev_bundle = global_settings.get('default_allow_dev_bundle')
            require_lifestream = global_settings.get('default_require_lifestream')
            min_lifestream_viewers = global_settings.get('default_min_lifestream_viewers')
        else:
            # No global settings, use hardcoded defaults
            buy_amount = 0.1
            min_market_cap = None
            max_market_cap = None
            slippage = None
            tip = None
            volume_24h = None
            min_transactions = None
            min_holders = None
            allow_multiple_buys = None
            max_multiple_buys = None
            max_top1_holder_pct = None
            max_top3_holders_pct = None
            max_top10_holders_pct = None
            max_top30_holders_pct = None
            min_smartscore = None
            min_top_holder_value = None
            min_kols = None
            min_migr_rate = None
            allow_dev_bundle = None
            require_lifestream = None
            min_lifestream_viewers = None
        
        # Process each channel
        activated_channels = []
        reactivated_channels = []
        already_active_channels = []
        
        for channel in text_channels:
            # Check if AFK mode already exists for this user/channel combination
            existing = await fetch_one(
                "SELECT * FROM afk_mode WHERE user_id = ? AND guild_id = ? AND channel_id = ?",
                (user_id, guild_id, channel.id)
            )
            
            if existing:
                if existing['is_active']:
                    already_active_channels.append(channel)
                else:
                    # Reactivate existing AFK mode
                    await execute_query(
                        "UPDATE afk_mode SET is_active = 1, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                        (existing['id'],)
                    )
                    reactivated_channels.append(channel)
            else:
                # Create new AFK mode entry with all settings
                await execute_query(
                    """INSERT INTO afk_mode (
                        user_id, guild_id, channel_id, buy_amount, min_market_cap, max_market_cap,
                        slippage, tip, volume_24h, min_transactions, min_holders,
                        allow_multiple_buys, max_multiple_buys,
                        max_top1_holder_pct, max_top3_holders_pct, max_top10_holders_pct, max_top30_holders_pct,
                        min_smartscore, min_top_holder_value, min_kols,
                        min_migr_rate, allow_dev_bundle, require_lifestream, min_lifestream_viewers
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (user_id, guild_id, channel.id, buy_amount, min_market_cap, max_market_cap,
                     slippage, tip, volume_24h, min_transactions, min_holders,
                     allow_multiple_buys, max_multiple_buys,
                     max_top1_holder_pct, max_top3_holders_pct, max_top10_holders_pct, max_top30_holders_pct,
                     min_smartscore, min_top_holder_value, min_kols,
                     min_migr_rate, allow_dev_bundle, require_lifestream, min_lifestream_viewers)
                )
                activated_channels.append(channel)
        
        # Create response message
        response_parts = ["✅ **AFK Mode Setup Complete!**\n"]
        
        if activated_channels:
            response_parts.append(f"🆕 **Newly Activated:** {len(activated_channels)} channels")
            for channel in activated_channels[:5]:  # Show first 5 channels
                response_parts.append(f"   • <#{channel.id}>")
            if len(activated_channels) > 5:
                response_parts.append(f"   • ... and {len(activated_channels) - 5} more")
            response_parts.append("")
        
        if reactivated_channels:
            response_parts.append(f"🔄 **Reactivated:** {len(reactivated_channels)} channels")
            for channel in reactivated_channels[:5]:  # Show first 5 channels
                response_parts.append(f"   • <#{channel.id}>")
            if len(reactivated_channels) > 5:
                response_parts.append(f"   • ... and {len(reactivated_channels) - 5} more")
            response_parts.append("")
        
        if already_active_channels:
            response_parts.append(f"ℹ️ **Already Active:** {len(already_active_channels)} channels")
            for channel in already_active_channels[:5]:  # Show first 5 channels
                response_parts.append(f"   • <#{channel.id}>")
            if len(already_active_channels) > 5:
                response_parts.append(f"   • ... and {len(already_active_channels) - 5} more")
            response_parts.append("")
        
        # Build settings summary
        max_mcap_text = f"{max_market_cap / 1_000_000:.1f}M" if max_market_cap else "No limit"
        settings_source = "from global settings" if global_settings else "(default)"
        
        response_parts.extend([
            f"💰 **Buy Amount:** {buy_amount} SOL {settings_source}",
            f"📊 **Max Market Cap:** {max_mcap_text}",
            "",
            "The bot will now automatically buy tokens when mints are detected in these channels.",
            "Use `/trading` → 🤖AFK SETTINGS to customize settings for individual channels."
        ])
        
        await interaction.followup.send("\n".join(response_parts), ephemeral=True)


class AFKDisableSelectorView(discord.ui.View):
    """View for selecting channels to disable AFK mode on"""
    def __init__(self, user_id: int, guild: discord.Guild, active_modes: list = None):
        super().__init__(timeout=300)
        self.user_id = user_id
        self.guild = guild
        self.active_modes = active_modes or []
        
        # Create select menu for channels
        options = []
        
        # Add "Disable All Channels" option first
        options.append(discord.SelectOption(
            label="🚫 Disable All Channels",
            description="Disable AFK mode for all channels across all servers",
            value="disable_all_channels"
        ))
        
        # Add "Disable This Server" option
        options.append(discord.SelectOption(
            label="🏠 Disable This Server",
            description="Disable AFK mode for all channels in this server",
            value="disable_this_server"
        ))
        
        # Add individual channels from this server if they exist
        for mode in self.active_modes[:23]:  # Limit to 23 to stay within Discord's 25 option limit
            # Get real channel name
            channel = guild.get_channel(mode['channel_id'])
            channel_name = channel.name if channel else f"Unknown Channel ({mode['channel_id']})"
            
            profit_threshold = mode['profit_threshold'] if mode['profit_threshold'] is not None else None
            profit_threshold_text = f"Target: {profit_threshold:.1f}%" if profit_threshold else "No target"
            options.append(discord.SelectOption(
                label=f"#{channel_name} - {mode['buy_amount']} SOL",
                description=f"Market cap: {mode['max_market_cap'] if mode['max_market_cap'] else 'No limit'} | {profit_threshold_text}",
                value=str(mode['channel_id'])
            ))
        
        select = discord.ui.Select(
            placeholder="Choose what to disable...",
            options=options,
            row=0,
            custom_id="afk_channel_disable_selector"
        )
        select.callback = self.channel_selected
        self.add_item(select)

    async def channel_selected(self, interaction: discord.Interaction):
        selection = interaction.data['values'][0]
        
        if selection == "disable_all_channels":
            # Handle "Disable All Channels" selection
            await self.process_disable_all_channels_selection(interaction)
            return
        
        if selection == "disable_this_server":
            # Handle "Disable This Server" selection
            await self.process_disable_this_server_selection(interaction)
            return
        
        try:
            channel_id = int(selection)
        except ValueError:
            await interaction.response.send_message("❌ Invalid channel ID.", ephemeral=True)
            return
        
        # Process individual channel disable
        await self.process_disable_single_channel(interaction, channel_id)
    
    async def process_disable_all_channels_selection(self, interaction: discord.Interaction):
        """Process disabling AFK mode for all channels across all servers"""
        user_id = interaction.user.id
        
        await interaction.response.defer(ephemeral=True)
        
        # Get all active AFK modes for this user across all servers
        from app.db import fetch_all, execute_query
        active_modes = await fetch_all(
            "SELECT * FROM afk_mode WHERE user_id = ? AND is_active = 1",
            (user_id,)
        )
        
        if not active_modes:
            await interaction.followup.send(
                "ℹ️ **No active AFK modes found**\n\n"
                "You don't have any active AFK modes to disable.",
                ephemeral=True
            )
            return
        
        # Disable all active AFK modes for this user across all servers
        await execute_query(
            "UPDATE afk_mode SET is_active = 0, updated_at = CURRENT_TIMESTAMP WHERE user_id = ? AND is_active = 1",
            (user_id,)
        )
        
        # Group channels by server for better organization
        servers_channels = {}
        for mode in active_modes:
            guild_id = mode['guild_id']
            if guild_id not in servers_channels:
                servers_channels[guild_id] = []
            servers_channels[guild_id].append(mode['channel_id'])
        
        # Create response message
        response_parts = [
            "✅ **All AFK Modes Disabled**\n",
            f"🚫 **Total channels disabled:** {len(active_modes)}",
            f"🌐 **Total servers affected:** {len(servers_channels)}\n"
        ]
        
        # Show channels by server (limit to first 3 servers to avoid message length issues)
        server_count = 0
        for guild_id, channel_ids in servers_channels.items():
            if server_count >= 3:
                remaining_servers = len(servers_channels) - 3
                response_parts.append(f"   • ... and {remaining_servers} more servers")
                break
            
            # Try to get guild name (might not be available if bot left the server)
            guild_name = "Unknown Server"
            try:
                guild = interaction.client.get_guild(guild_id)
                if guild:
                    guild_name = guild.name
            except:
                pass
            
            response_parts.append(f"**{guild_name}:** {len(channel_ids)} channels")
            for channel_id in channel_ids[:3]:  # Show first 3 channels per server
                response_parts.append(f"   • <#{channel_id}>")
            if len(channel_ids) > 3:
                response_parts.append(f"   • ... and {len(channel_ids) - 3} more")
            response_parts.append("")
            server_count += 1
        
        response_parts.extend([
            "All AFK modes have been disabled across all servers.",
            "Use `/afk` to reactivate AFK mode for specific channels."
        ])
        
        await interaction.followup.send("\n".join(response_parts), ephemeral=True)
    
    async def process_disable_this_server_selection(self, interaction: discord.Interaction):
        """Process disabling AFK mode for all channels in the current server"""
        user_id = interaction.user.id
        guild_id = interaction.guild.id if interaction.guild else None
        
        if not guild_id:
            await interaction.response.send_message("❌ This command can only be used in a server.", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        # Get active AFK modes for this user in this guild
        from app.db import fetch_all, execute_query
        active_modes = await fetch_all(
            "SELECT * FROM afk_mode WHERE user_id = ? AND guild_id = ? AND is_active = 1",
            (user_id, guild_id)
        )
        
        if not active_modes:
            await interaction.followup.send(
                "ℹ️ **No active AFK modes found**\n\n"
                "You don't have any active AFK modes in this server to disable.",
                ephemeral=True
            )
            return
        
        # Disable all active AFK modes for this user in this guild
        await execute_query(
            "UPDATE afk_mode SET is_active = 0, updated_at = CURRENT_TIMESTAMP WHERE user_id = ? AND guild_id = ? AND is_active = 1",
            (user_id, guild_id)
        )
        
        channels_text = "\n".join([f"• <#{mode['channel_id']}>" for mode in active_modes])
        await interaction.followup.send(
            f"✅ **AFK mode disabled for this server**\n\n"
            f"**Disabled channels:**\n{channels_text}\n\n"
            f"Use `/afk` to reactivate AFK mode for any channel.",
            ephemeral=True
        )
    
    async def process_disable_single_channel(self, interaction: discord.Interaction, channel_id: int):
        """Process disabling AFK mode for a single channel"""
        user_id = interaction.user.id
        guild_id = interaction.guild.id if interaction.guild else None
        
        if not guild_id:
            await interaction.response.send_message("❌ This command can only be used in a server.", ephemeral=True)
            return
        
        # Find the AFK mode in our active_modes list
        afk_mode = next((mode for mode in self.active_modes if mode['channel_id'] == channel_id), None)
        
        if not afk_mode:
            await interaction.response.send_message(
                f"❌ No AFK mode found for <#{channel_id}>.",
                ephemeral=True
            )
            return
        
        # Disable the AFK mode
        from app.db import execute_query
        try:
            afk_id = afk_mode['id']
        except (KeyError, IndexError):
            afk_id = None
        
        if afk_id:
            await execute_query(
                "UPDATE afk_mode SET is_active = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (afk_id,)
            )
        
        try:
            profit_threshold = afk_mode['profit_threshold'] if afk_mode['profit_threshold'] is not None else None
            buy_amount = afk_mode['buy_amount']
            max_market_cap = afk_mode['max_market_cap']
        except (KeyError, IndexError):
            profit_threshold = None
            buy_amount = 0.1
            max_market_cap = None
            
        profit_threshold_text = f"{profit_threshold:.1f}%" if profit_threshold else "Not set"
        await interaction.response.send_message(
            f"✅ **AFK mode disabled**\n\n"
            f"📺 **Channel:** <#{channel_id}>\n"
            f"💰 **Was buying:** {buy_amount} SOL\n"
            f"📊 **Market cap limit:** {max_market_cap if max_market_cap else 'No limit'}\n"
            f"🎯 **Profit threshold:** {profit_threshold_text}\n\n"
            f"Use `/afk` to reactivate AFK mode for this channel.",
            ephemeral=True
        )


class AFKLocalBasicsModal(discord.ui.Modal):
    """Modal for local AFK basics settings"""
    def __init__(self, afk_mode: dict):
        super().__init__(title="🔧 Basics Settings")
        self.afk_mode = afk_mode
        
        # Amount (SOL)
        self.amount_input = discord.ui.TextInput(
            label="Amount (SOL)",
            placeholder="Buy amount in SOL (e.g., 0.1)",
            required=False,
            max_length=10,
            default=str(afk_mode.get('buy_amount', '0.1')) if afk_mode.get('buy_amount') else '0.1'
        )
        self.add_item(self.amount_input)
        
        # Min MCAP
        self.min_mcap_input = discord.ui.TextInput(
            label="Min MCAP",
            placeholder="e.g., 100K, 1M, 10M, 1B",
            required=False,
            max_length=20,
            default=str(afk_mode.get('min_market_cap', '') / 1_000_000) if afk_mode.get('min_market_cap') else ''
        )
        self.add_item(self.min_mcap_input)
        
        # Max MCAP
        self.max_mcap_input = discord.ui.TextInput(
            label="Max MCAP",
            placeholder="e.g., 100K, 1M, 10M, 1B",
            required=False,
            max_length=20,
            default=str(afk_mode.get('max_market_cap', '') / 1_000_000) if afk_mode.get('max_market_cap') else ''
        )
        self.add_item(self.max_mcap_input)
        
        # Slippage %
        self.slippage_input = discord.ui.TextInput(
            label="Slippage %",
            placeholder="Slippage percentage (e.g., 10)",
            required=False,
            max_length=10,
            default=str(afk_mode.get('slippage', '')) if afk_mode.get('slippage') else ''
        )
        self.add_item(self.slippage_input)
        
        # Tip
        self.tip_input = discord.ui.TextInput(
            label="Tip (SOL)",
            placeholder="Transaction tip in SOL (e.g., 0.001)",
            required=False,
            max_length=10,
            default=str(afk_mode.get('tip', '')) if afk_mode.get('tip') else ''
        )
        self.add_item(self.tip_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Parse values
            amount = float(self.amount_input.value) if self.amount_input.value.strip() else None
            min_mcap = parse_market_cap_input(self.min_mcap_input.value)
            max_mcap = parse_market_cap_input(self.max_mcap_input.value)
            slippage = float(self.slippage_input.value) if self.slippage_input.value.strip() else None
            tip = float(self.tip_input.value) if self.tip_input.value.strip() else None
            
            # Validate
            if amount is not None and (amount <= 0 or amount > 100):
                await interaction.followup.send("❌ Amount must be between 0.001 and 100 SOL.", ephemeral=True)
                return
            if slippage is not None and (slippage < 0 or slippage > 100):
                await interaction.followup.send("❌ Slippage must be between 0 and 100%.", ephemeral=True)
                return
            
            # Update database and mark as custom (not using global settings)
            await execute_query(
                """UPDATE afk_mode SET buy_amount = ?, min_market_cap = ?, max_market_cap = ?, slippage = ?, tip = ?, global_set = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?""",
                (amount, min_mcap, max_mcap, slippage, tip, self.afk_mode['id'])
            )
            
            await interaction.followup.send(
                f"✅ **Basics Settings Updated**\n\n"
                f"📺 **Channel:** <#{self.afk_mode['channel_id']}>\n"
                f"💰 **Amount:** {amount or 'Not set'} SOL\n"
                f"📊 **Min MCAP:** {format_mcap(min_mcap)}\n"
                f"📊 **Max MCAP:** {format_mcap(max_mcap)}\n"
                f"📈 **Slippage:** {f'{slippage}%' if slippage else 'Not set'}\n"
                f"💸 **Tip:** {f'{tip} SOL' if tip else 'Not set'}",
                ephemeral=True
            )
        except ValueError as e:
            await interaction.followup.send(f"❌ Invalid input: {str(e)}", ephemeral=True)
        except Exception as e:
            print(f"Error updating basics settings: {e}")
            await interaction.followup.send("❌ Error updating settings.", ephemeral=True)


class AFKLocalActivityModal(discord.ui.Modal):
    """Modal for local AFK activity settings"""
    def __init__(self, afk_mode: dict):
        super().__init__(title="🔧 Activity Settings")
        self.afk_mode = afk_mode
        
        # Min Volume
        self.min_volume_input = discord.ui.TextInput(
            label="Min Volume (USD)",
            placeholder="Minimum 24h volume in USD (e.g., 5000)",
            required=False,
            max_length=20,
            default=str(afk_mode.get('volume_24h', '')) if afk_mode.get('volume_24h') else ''
        )
        self.add_item(self.min_volume_input)
        
        # Min Transactions #
        self.min_txns_input = discord.ui.TextInput(
            label="Min Transactions #",
            placeholder="Minimum number of transactions (e.g., 100)",
            required=False,
            max_length=20,
            default=str(afk_mode.get('min_transactions', '')) if afk_mode.get('min_transactions') else ''
        )
        self.add_item(self.min_txns_input)
        
        # Min Holders #
        self.min_holders_input = discord.ui.TextInput(
            label="Min Holders #",
            placeholder="Minimum number of holders (e.g., 50)",
            required=False,
            max_length=20,
            default=str(afk_mode.get('min_holders', '')) if afk_mode.get('min_holders') else ''
        )
        self.add_item(self.min_holders_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Parse values
            min_volume = float(self.min_volume_input.value) if self.min_volume_input.value.strip() else None
            min_txns = int(self.min_txns_input.value) if self.min_txns_input.value.strip() else None
            min_holders = int(self.min_holders_input.value) if self.min_holders_input.value.strip() else None
            
            # Update database and mark as custom (not using global settings)
            await execute_query(
                """UPDATE afk_mode SET volume_24h = ?, min_transactions = ?, min_holders = ?, global_set = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?""",
                (min_volume, min_txns, min_holders, self.afk_mode['id'])
            )
            
            await interaction.followup.send(
                f"✅ **Activity Settings Updated**\n\n"
                f"📺 **Channel:** <#{self.afk_mode['channel_id']}>\n"
                f"📈 **Min Volume:** {f'${min_volume:,.0f}' if min_volume else 'Not set'}\n"
                f"🔄 **Min Transactions:** {min_txns or 'Not set'}\n"
                f"👥 **Min Holders:** {min_holders or 'Not set'}",
                ephemeral=True
            )
        except ValueError:
            await interaction.followup.send("❌ Invalid input. Please enter valid numbers.", ephemeral=True)
        except Exception as e:
            print(f"Error updating activity settings: {e}")
            await interaction.followup.send("❌ Error updating settings.", ephemeral=True)


class AFKLocalMultipleBuysModal(discord.ui.Modal):
    """Modal for local AFK multiple buys settings"""
    def __init__(self, afk_mode: dict):
        super().__init__(title="🔧 Multiple Buys Settings")
        self.afk_mode = afk_mode
        
        # Allow multiple buys
        self.allow_multiple_input = discord.ui.TextInput(
            label="Allow multiple buys (YES/NO)",
            placeholder="Enter YES or NO",
            required=False,
            max_length=3,
            default='YES' if afk_mode.get('allow_multiple_buys', False) else 'NO'
        )
        self.add_item(self.allow_multiple_input)
        
        # Max multiple buys
        self.max_multiple_input = discord.ui.TextInput(
            label="Max multiple buys",
            placeholder="Maximum number of buys (e.g., 3)",
            required=False,
            max_length=10,
            default=str(afk_mode.get('max_multiple_buys', '3')) if afk_mode.get('max_multiple_buys') else '3'
        )
        self.add_item(self.max_multiple_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Parse values
            allow_multiple = self.allow_multiple_input.value.strip().upper() in ['YES', 'Y', '1', 'TRUE']
            max_multiple = int(self.max_multiple_input.value) if self.max_multiple_input.value.strip() else 3
            
            # Validate
            if max_multiple < 1 or max_multiple > 100:
                await interaction.followup.send("❌ Max multiple buys must be between 1 and 100.", ephemeral=True)
                return
            
            # Update database and mark as custom (not using global settings)
            await execute_query(
                """UPDATE afk_mode SET allow_multiple_buys = ?, max_multiple_buys = ?, global_set = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?""",
                (allow_multiple, max_multiple, self.afk_mode['id'])
            )
            
            await interaction.followup.send(
                f"✅ **Multiple Buys Settings Updated**\n\n"
                f"📺 **Channel:** <#{self.afk_mode['channel_id']}>\n"
                f"✅ **Allow Multiple Buys:** {'YES ✅' if allow_multiple else 'NO'}\n"
                f"🔢 **Max Multiple Buys:** {max_multiple}",
                ephemeral=True
            )
        except ValueError:
            await interaction.followup.send("❌ Invalid input. Please enter valid numbers.", ephemeral=True)
        except Exception as e:
            print(f"Error updating multiple buys settings: {e}")
            await interaction.followup.send("❌ Error updating settings.", ephemeral=True)


class AFKLocalTopHoldersModal(discord.ui.Modal):
    """Modal for local AFK top holders settings"""
    def __init__(self, afk_mode: dict):
        super().__init__(title="🔧 Top Holders Settings")
        self.afk_mode = afk_mode
        
        # Max TOP 1 Holder %
        self.top1_input = discord.ui.TextInput(
            label="Max TOP 1 Holder %",
            placeholder="Max percentage for top 1 holder (e.g., 10)",
            required=False,
            max_length=10,
            default=str(afk_mode.get('max_top1_holder_pct', '')) if afk_mode.get('max_top1_holder_pct') else ''
        )
        self.add_item(self.top1_input)
        
        # Max TOP 3 Holders %
        self.top3_input = discord.ui.TextInput(
            label="Max TOP 3 Holders %",
            placeholder="Max percentage for top 3 holders (e.g., 30)",
            required=False,
            max_length=10,
            default=str(afk_mode.get('max_top3_holders_pct', '')) if afk_mode.get('max_top3_holders_pct') else ''
        )
        self.add_item(self.top3_input)
        
        # Max TOP 10 Holders %
        self.top10_input = discord.ui.TextInput(
            label="Max TOP 10 Holders %",
            placeholder="Max percentage for top 10 holders (e.g., 50)",
            required=False,
            max_length=10,
            default=str(afk_mode.get('max_top10_holders_pct', '')) if afk_mode.get('max_top10_holders_pct') else ''
        )
        self.add_item(self.top10_input)
        
        # Max TOP 30 Holders %
        self.top30_input = discord.ui.TextInput(
            label="Max TOP 30 Holders %",
            placeholder="Max percentage for top 30 holders (e.g., 70)",
            required=False,
            max_length=10,
            default=str(afk_mode.get('max_top30_holders_pct', '')) if afk_mode.get('max_top30_holders_pct') else ''
        )
        self.add_item(self.top30_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Parse values
            top1 = float(self.top1_input.value) if self.top1_input.value.strip() else None
            top3 = float(self.top3_input.value) if self.top3_input.value.strip() else None
            top10 = float(self.top10_input.value) if self.top10_input.value.strip() else None
            top30 = float(self.top30_input.value) if self.top30_input.value.strip() else None
            
            # Validate
            for val, name in [(top1, 'Top 1'), (top3, 'Top 3'), (top10, 'Top 10'), (top30, 'Top 30')]:
                if val is not None and (val < 0 or val > 100):
                    await interaction.followup.send(f"❌ {name} must be between 0 and 100%.", ephemeral=True)
                    return
            
            # Update database and mark as custom (not using global settings)
            await execute_query(
                """UPDATE afk_mode SET max_top1_holder_pct = ?, max_top3_holders_pct = ?, max_top10_holders_pct = ?, max_top30_holders_pct = ?, global_set = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?""",
                (top1, top3, top10, top30, self.afk_mode['id'])
            )
            
            await interaction.followup.send(
                f"✅ **Top Holders Settings Updated**\n\n"
                f"📺 **Channel:** <#{self.afk_mode['channel_id']}>\n"
                f"👤 **Max TOP 1:** {f'{top1}%' if top1 else 'Not set'}\n"
                f"👥 **Max TOP 3:** {f'{top3}%' if top3 else 'Not set'}\n"
                f"👥 **Max TOP 10:** {f'{top10}%' if top10 else 'Not set'}\n"
                f"👥 **Max TOP 30:** {f'{top30}%' if top30 else 'Not set'}",
                ephemeral=True
            )
        except ValueError:
            await interaction.followup.send("❌ Invalid input. Please enter valid numbers.", ephemeral=True)
        except Exception as e:
            print(f"Error updating top holders settings: {e}")
            await interaction.followup.send("❌ Error updating settings.", ephemeral=True)


class AFKLocalSmartsModal(discord.ui.Modal):
    """Modal for local AFK smarts settings"""
    def __init__(self, afk_mode: dict):
        super().__init__(title="🔧 SMARTS Settings")
        self.afk_mode = afk_mode
        
        # SMARTSCORE MIN
        self.smartscore_input = discord.ui.TextInput(
            label="SMARTSCORE MIN",
            placeholder="Minimum smart score (e.g., 50)",
            required=False,
            max_length=10,
            default=str(afk_mode.get('min_smartscore', '')) if afk_mode.get('min_smartscore') else ''
        )
        self.add_item(self.smartscore_input)
        
        # Total TOP Holder Value
        self.top_holder_value_input = discord.ui.TextInput(
            label="Total TOP Holder Value (USD)",
            placeholder="Minimum total top holder value (e.g., 100000)",
            required=False,
            max_length=20,
            default=str(afk_mode.get('min_top_holder_value', '')) if afk_mode.get('min_top_holder_value') else ''
        )
        self.add_item(self.top_holder_value_input)
        
        # KOLs # MIN
        self.min_kols_input = discord.ui.TextInput(
            label="KOLs # MIN",
            placeholder="Minimum number of KOLs (e.g., 1)",
            required=False,
            max_length=10,
            default=str(afk_mode.get('min_kols', '')) if afk_mode.get('min_kols') else ''
        )
        self.add_item(self.min_kols_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Parse values
            smartscore = float(self.smartscore_input.value) if self.smartscore_input.value.strip() else None
            top_holder_value = float(self.top_holder_value_input.value) if self.top_holder_value_input.value.strip() else None
            min_kols = int(self.min_kols_input.value) if self.min_kols_input.value.strip() else None
            
            # Update database and mark as custom (not using global settings)
            await execute_query(
                """UPDATE afk_mode SET min_smartscore = ?, min_top_holder_value = ?, min_kols = ?, global_set = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?""",
                (smartscore, top_holder_value, min_kols, self.afk_mode['id'])
            )
            
            await interaction.followup.send(
                f"✅ **SMARTS Settings Updated**\n\n"
                f"📺 **Channel:** <#{self.afk_mode['channel_id']}>\n"
                f"🧠 **Min Smart Score:** {smartscore or 'Not set'}\n"
                f"💎 **Min Top Holder Value:** {f'${top_holder_value:,.0f}' if top_holder_value else 'Not set'}\n"
                f"👑 **Min KOLs:** {min_kols or 'Not set'}",
                ephemeral=True
            )
        except ValueError:
            await interaction.followup.send("❌ Invalid input. Please enter valid numbers.", ephemeral=True)
        except Exception as e:
            print(f"Error updating smarts settings: {e}")
            await interaction.followup.send("❌ Error updating settings.", ephemeral=True)


class AFKLocalDevModal(discord.ui.Modal):
    """Modal for local AFK dev settings"""
    def __init__(self, afk_mode: dict):
        super().__init__(title="🔧 DEV Settings")
        self.afk_mode = afk_mode
        
        # Min Migr RATE%
        self.min_migr_rate_input = discord.ui.TextInput(
            label="Min Migr RATE%",
            placeholder="Minimum migration rate % (e.g., 50)",
            required=False,
            max_length=10,
            default=str(afk_mode.get('min_migr_rate', '')) if afk_mode.get('min_migr_rate') else ''
        )
        self.add_item(self.min_migr_rate_input)
        
        # Dev bundle YES/NO
        self.dev_bundle_input = discord.ui.TextInput(
            label="Dev bundle (YES/NO)",
            placeholder="Allow dev bundles? YES or NO",
            required=False,
            max_length=3,
            default='YES' if afk_mode.get('allow_dev_bundle', False) else 'NO'
        )
        self.add_item(self.dev_bundle_input)
        
        # LIFESTREAM YES/NO
        self.lifestream_input = discord.ui.TextInput(
            label="LIFESTREAM (YES/NO)",
            placeholder="Require livestream? YES or NO",
            required=False,
            max_length=3,
            default='YES' if afk_mode.get('require_lifestream', False) else 'NO'
        )
        self.add_item(self.lifestream_input)
        
        # MIN LIFESTREAM VIEWERS
        self.min_viewers_input = discord.ui.TextInput(
            label="MIN LIFESTREAM VIEWERS",
            placeholder="Minimum livestream viewers (e.g., 10)",
            required=False,
            max_length=10,
            default=str(afk_mode.get('min_lifestream_viewers', '')) if afk_mode.get('min_lifestream_viewers') else ''
        )
        self.add_item(self.min_viewers_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Parse values
            min_migr_rate = float(self.min_migr_rate_input.value) if self.min_migr_rate_input.value.strip() else None
            dev_bundle = self.dev_bundle_input.value.strip().upper() in ['YES', 'Y', '1', 'TRUE']
            lifestream = self.lifestream_input.value.strip().upper() in ['YES', 'Y', '1', 'TRUE']
            min_viewers = int(self.min_viewers_input.value) if self.min_viewers_input.value.strip() else None
            
            # Validate
            if min_migr_rate is not None and (min_migr_rate < 0 or min_migr_rate > 100):
                await interaction.followup.send("❌ Min migration rate must be between 0 and 100%.", ephemeral=True)
                return
            
            # Update database and mark as custom (not using global settings)
            await execute_query(
                """UPDATE afk_mode SET min_migr_rate = ?, allow_dev_bundle = ?, require_lifestream = ?, min_lifestream_viewers = ?, global_set = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?""",
                (min_migr_rate, dev_bundle, lifestream, min_viewers, self.afk_mode['id'])
            )
            
            await interaction.followup.send(
                f"✅ **DEV Settings Updated**\n\n"
                f"📺 **Channel:** <#{self.afk_mode['channel_id']}>\n"
                f"📊 **Min Migr Rate:** {f'{min_migr_rate}%' if min_migr_rate else 'Not set'}\n"
                f"📦 **Dev Bundle:** {'YES ✅' if dev_bundle else 'NO'}\n"
                f"📺 **Livestream:** {'YES ✅' if lifestream else 'NO'}\n"
                f"👀 **Min Viewers:** {min_viewers or 'Not set'}",
                ephemeral=True
            )
        except ValueError:
            await interaction.followup.send("❌ Invalid input. Please enter valid numbers.", ephemeral=True)
        except Exception as e:
            print(f"Error updating dev settings: {e}")
            await interaction.followup.send("❌ Error updating settings.", ephemeral=True)


class AFKGlobalBasicsModal(discord.ui.Modal):
    """Modal for global AFK basics settings"""
    def __init__(self, user_id: int, guild_id: int):
        super().__init__(title="🔧 Global Basics Settings")
        self.user_id = user_id
        self.guild_id = guild_id
        
        # Fetch current settings
        async def get_defaults():
            settings = await fetch_one("SELECT * FROM afk_global_settings WHERE user_id = ?", (user_id,))
            return settings if settings else {}
        
        # We need to call this synchronously for initialization
        # We'll just use empty defaults and load them in the modal
        self.amount_input = discord.ui.TextInput(
            label="Amount (SOL)",
            placeholder="Default buy amount in SOL (e.g., 0.1)",
            required=False,
            max_length=10
        )
        self.add_item(self.amount_input)
        
        self.min_mcap_input = discord.ui.TextInput(
            label="Min MCAP",
            placeholder="e.g., 100K, 1M, 10M, 1B",
            required=False,
            max_length=20
        )
        self.add_item(self.min_mcap_input)
        
        self.max_mcap_input = discord.ui.TextInput(
            label="Max MCAP",
            placeholder="e.g., 100K, 1M, 10M, 1B",
            required=False,
            max_length=20
        )
        self.add_item(self.max_mcap_input)
        
        self.slippage_input = discord.ui.TextInput(
            label="Slippage %",
            placeholder="Default slippage percentage (e.g., 10)",
            required=False,
            max_length=10
        )
        self.add_item(self.slippage_input)
        
        self.tip_input = discord.ui.TextInput(
            label="Tip (SOL)",
            placeholder="Default transaction tip (e.g., 0.001)",
            required=False,
            max_length=10
        )
        self.add_item(self.tip_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            amount = float(self.amount_input.value) if self.amount_input.value.strip() else None
            min_mcap = parse_market_cap_input(self.min_mcap_input.value)
            max_mcap = parse_market_cap_input(self.max_mcap_input.value)
            slippage = float(self.slippage_input.value) if self.slippage_input.value.strip() else None
            tip = float(self.tip_input.value) if self.tip_input.value.strip() else None
            
            # Validate
            if amount is not None and (amount <= 0 or amount > 100):
                await interaction.followup.send("❌ Amount must be between 0.001 and 100 SOL.", ephemeral=True)
                return
            
            # Update or insert global settings
            await execute_query(
                """INSERT INTO afk_global_settings (user_id, default_buy_amount, default_min_market_cap, default_max_market_cap, default_slippage, default_tip, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                   ON CONFLICT(user_id) DO UPDATE SET
                   default_buy_amount = COALESCE(excluded.default_buy_amount, default_buy_amount),
                   default_min_market_cap = COALESCE(excluded.default_min_market_cap, default_min_market_cap),
                   default_max_market_cap = COALESCE(excluded.default_max_market_cap, default_max_market_cap),
                   default_slippage = COALESCE(excluded.default_slippage, default_slippage),
                   default_tip = COALESCE(excluded.default_tip, default_tip),
                   updated_at = CURRENT_TIMESTAMP""",
                (self.user_id, amount, min_mcap, max_mcap, slippage, tip)
            )
            
            # Update all channels with global_set=1 for this user
            await execute_query(
                """UPDATE afk_mode 
                   SET buy_amount = COALESCE(?, buy_amount),
                       min_market_cap = COALESCE(?, min_market_cap),
                       max_market_cap = COALESCE(?, max_market_cap),
                       slippage = COALESCE(?, slippage),
                       tip = COALESCE(?, tip),
                       updated_at = CURRENT_TIMESTAMP
                   WHERE user_id = ? AND global_set = 1""",
                (amount, min_mcap, max_mcap, slippage, tip, self.user_id)
            )
            
            # Count affected channels
            affected = await fetch_one(
                "SELECT COUNT(*) as count FROM afk_mode WHERE user_id = ? AND global_set = 1",
                (self.user_id,)
            )
            affected_count = affected['count'] if affected else 0
            
            await interaction.followup.send(
                f"✅ **Global Basics Settings Updated**\n\n"
                f"💰 **Amount:** {amount or 'Not set'} SOL\n"
                f"📊 **Min MCAP:** {format_mcap(min_mcap)}\n"
                f"📊 **Max MCAP:** {format_mcap(max_mcap)}\n"
                f"📈 **Slippage:** {f'{slippage}%' if slippage else 'Not set'}\n"
                f"💸 **Tip:** {f'{tip} SOL' if tip else 'Not set'}\n\n"
                f"📢 **{affected_count} channel(s)** using global settings were updated.",
                ephemeral=True
            )
        except ValueError as e:
            await interaction.followup.send(f"❌ Invalid input: {str(e)}", ephemeral=True)
        except Exception as e:
            print(f"Error updating global basics: {e}")
            await interaction.followup.send("❌ Error updating settings.", ephemeral=True)


class AFKGlobalActivityModal(discord.ui.Modal):
    """Modal for global AFK activity settings"""
    def __init__(self, user_id: int, guild_id: int):
        super().__init__(title="🔧 Global Activity Settings")
        self.user_id = user_id
        self.guild_id = guild_id
        
        self.min_volume_input = discord.ui.TextInput(
            label="Min Volume (USD)",
            placeholder="Default minimum 24h volume (e.g., 5000)",
            required=False,
            max_length=20
        )
        self.add_item(self.min_volume_input)
        
        self.min_txns_input = discord.ui.TextInput(
            label="Min Transactions #",
            placeholder="Default minimum transactions (e.g., 100)",
            required=False,
            max_length=20
        )
        self.add_item(self.min_txns_input)
        
        self.min_holders_input = discord.ui.TextInput(
            label="Min Holders #",
            placeholder="Default minimum holders (e.g., 50)",
            required=False,
            max_length=20
        )
        self.add_item(self.min_holders_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            min_volume = float(self.min_volume_input.value) if self.min_volume_input.value.strip() else None
            min_txns = int(self.min_txns_input.value) if self.min_txns_input.value.strip() else None
            min_holders = int(self.min_holders_input.value) if self.min_holders_input.value.strip() else None
            
            await execute_query(
                """INSERT INTO afk_global_settings (user_id, default_volume_24h, default_min_transactions, default_min_holders, updated_at)
                   VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                   ON CONFLICT(user_id) DO UPDATE SET
                   default_volume_24h = COALESCE(excluded.default_volume_24h, default_volume_24h),
                   default_min_transactions = COALESCE(excluded.default_min_transactions, default_min_transactions),
                   default_min_holders = COALESCE(excluded.default_min_holders, default_min_holders),
                   updated_at = CURRENT_TIMESTAMP""",
                (self.user_id, min_volume, min_txns, min_holders)
            )
            
            # Update all channels with global_set=1 for this user
            await execute_query(
                """UPDATE afk_mode 
                   SET volume_24h = COALESCE(?, volume_24h),
                       min_transactions = COALESCE(?, min_transactions),
                       min_holders = COALESCE(?, min_holders),
                       updated_at = CURRENT_TIMESTAMP
                   WHERE user_id = ? AND global_set = 1""",
                (min_volume, min_txns, min_holders, self.user_id)
            )
            
            # Count affected channels
            affected = await fetch_one(
                "SELECT COUNT(*) as count FROM afk_mode WHERE user_id = ? AND global_set = 1",
                (self.user_id,)
            )
            affected_count = affected['count'] if affected else 0
            
            await interaction.followup.send(
                f"✅ **Global Activity Settings Updated**\n\n"
                f"📈 **Min Volume:** {f'${min_volume:,.0f}' if min_volume else 'Not set'}\n"
                f"🔄 **Min Transactions:** {min_txns or 'Not set'}\n"
                f"👥 **Min Holders:** {min_holders or 'Not set'}\n\n"
                f"📢 **{affected_count} channel(s)** using global settings were updated.",
                ephemeral=True
            )
        except ValueError:
            await interaction.followup.send("❌ Invalid input. Please enter valid numbers.", ephemeral=True)
        except Exception as e:
            print(f"Error updating global activity: {e}")
            await interaction.followup.send("❌ Error updating settings.", ephemeral=True)


class AFKGlobalMultipleBuysModal(discord.ui.Modal):
    """Modal for global AFK multiple buys settings"""
    def __init__(self, user_id: int, guild_id: int):
        super().__init__(title="🔧 Global Multiple Buys")
        self.user_id = user_id
        self.guild_id = guild_id
        
        self.allow_multiple_input = discord.ui.TextInput(
            label="Allow multiple buys (YES/NO)",
            placeholder="Default: YES or NO",
            required=False,
            max_length=3
        )
        self.add_item(self.allow_multiple_input)
        
        self.max_multiple_input = discord.ui.TextInput(
            label="Max multiple buys",
            placeholder="Default maximum buys (e.g., 3)",
            required=False,
            max_length=10
        )
        self.add_item(self.max_multiple_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            allow_multiple = self.allow_multiple_input.value.strip().upper() in ['YES', 'Y', '1', 'TRUE'] if self.allow_multiple_input.value.strip() else None
            max_multiple = int(self.max_multiple_input.value) if self.max_multiple_input.value.strip() else None
            
            await execute_query(
                """INSERT INTO afk_global_settings (user_id, default_allow_multiple_buys, default_max_multiple_buys, updated_at)
                   VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                   ON CONFLICT(user_id) DO UPDATE SET
                   default_allow_multiple_buys = COALESCE(excluded.default_allow_multiple_buys, default_allow_multiple_buys),
                   default_max_multiple_buys = COALESCE(excluded.default_max_multiple_buys, default_max_multiple_buys),
                   updated_at = CURRENT_TIMESTAMP""",
                (self.user_id, allow_multiple, max_multiple)
            )
            
            # Update all channels with global_set=1 for this user
            await execute_query(
                """UPDATE afk_mode 
                   SET allow_multiple_buys = COALESCE(?, allow_multiple_buys),
                       max_multiple_buys = COALESCE(?, max_multiple_buys),
                       updated_at = CURRENT_TIMESTAMP
                   WHERE user_id = ? AND global_set = 1""",
                (allow_multiple, max_multiple, self.user_id)
            )
            
            # Count affected channels
            affected = await fetch_one(
                "SELECT COUNT(*) as count FROM afk_mode WHERE user_id = ? AND global_set = 1",
                (self.user_id,)
            )
            affected_count = affected['count'] if affected else 0
            
            await interaction.followup.send(
                f"✅ **Global Multiple Buys Updated**\n\n"
                f"✅ **Allow Multiple:** {'YES ✅' if allow_multiple else 'NO' if allow_multiple is not None else 'Not set'}\n"
                f"🔢 **Max Multiple:** {max_multiple or 'Not set'}\n\n"
                f"📢 **{affected_count} channel(s)** using global settings were updated.",
                ephemeral=True
            )
        except ValueError:
            await interaction.followup.send("❌ Invalid input.", ephemeral=True)
        except Exception as e:
            print(f"Error updating global multiple buys: {e}")
            await interaction.followup.send("❌ Error updating settings.", ephemeral=True)


class AFKGlobalTopHoldersModal(discord.ui.Modal):
    """Modal for global AFK top holders settings"""
    def __init__(self, user_id: int, guild_id: int):
        super().__init__(title="🔧 Global Top Holders")
        self.user_id = user_id
        self.guild_id = guild_id
        
        self.top1_input = discord.ui.TextInput(
            label="Max TOP 1 Holder %",
            placeholder="Default max top 1 holder % (e.g., 10)",
            required=False,
            max_length=10
        )
        self.add_item(self.top1_input)
        
        self.top3_input = discord.ui.TextInput(
            label="Max TOP 3 Holders %",
            placeholder="Default max top 3 holders % (e.g., 30)",
            required=False,
            max_length=10
        )
        self.add_item(self.top3_input)
        
        self.top10_input = discord.ui.TextInput(
            label="Max TOP 10 Holders %",
            placeholder="Default max top 10 holders % (e.g., 50)",
            required=False,
            max_length=10
        )
        self.add_item(self.top10_input)
        
        self.top30_input = discord.ui.TextInput(
            label="Max TOP 30 Holders %",
            placeholder="Default max top 30 holders % (e.g., 70)",
            required=False,
            max_length=10
        )
        self.add_item(self.top30_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            top1 = float(self.top1_input.value) if self.top1_input.value.strip() else None
            top3 = float(self.top3_input.value) if self.top3_input.value.strip() else None
            top10 = float(self.top10_input.value) if self.top10_input.value.strip() else None
            top30 = float(self.top30_input.value) if self.top30_input.value.strip() else None
            
            await execute_query(
                """INSERT INTO afk_global_settings (user_id, default_max_top1_holder_pct, default_max_top3_holders_pct, default_max_top10_holders_pct, default_max_top30_holders_pct, updated_at)
                   VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                   ON CONFLICT(user_id) DO UPDATE SET
                   default_max_top1_holder_pct = COALESCE(excluded.default_max_top1_holder_pct, default_max_top1_holder_pct),
                   default_max_top3_holders_pct = COALESCE(excluded.default_max_top3_holders_pct, default_max_top3_holders_pct),
                   default_max_top10_holders_pct = COALESCE(excluded.default_max_top10_holders_pct, default_max_top10_holders_pct),
                   default_max_top30_holders_pct = COALESCE(excluded.default_max_top30_holders_pct, default_max_top30_holders_pct),
                   updated_at = CURRENT_TIMESTAMP""",
                (self.user_id, top1, top3, top10, top30)
            )
            
            # Update all channels with global_set=1 for this user
            await execute_query(
                """UPDATE afk_mode 
                   SET max_top1_holder_pct = COALESCE(?, max_top1_holder_pct),
                       max_top3_holders_pct = COALESCE(?, max_top3_holders_pct),
                       max_top10_holders_pct = COALESCE(?, max_top10_holders_pct),
                       max_top30_holders_pct = COALESCE(?, max_top30_holders_pct),
                       updated_at = CURRENT_TIMESTAMP
                   WHERE user_id = ? AND global_set = 1""",
                (top1, top3, top10, top30, self.user_id)
            )
            
            # Count affected channels
            affected = await fetch_one(
                "SELECT COUNT(*) as count FROM afk_mode WHERE user_id = ? AND global_set = 1",
                (self.user_id,)
            )
            affected_count = affected['count'] if affected else 0
            
            await interaction.followup.send(
                f"✅ **Global Top Holders Updated**\n\n"
                f"👤 **Max TOP 1:** {f'{top1}%' if top1 else 'Not set'}\n"
                f"👥 **Max TOP 3:** {f'{top3}%' if top3 else 'Not set'}\n"
                f"👥 **Max TOP 10:** {f'{top10}%' if top10 else 'Not set'}\n"
                f"👥 **Max TOP 30:** {f'{top30}%' if top30 else 'Not set'}\n\n"
                f"📢 **{affected_count} channel(s)** using global settings were updated.",
                ephemeral=True
            )
        except ValueError:
            await interaction.followup.send("❌ Invalid input.", ephemeral=True)
        except Exception as e:
            print(f"Error updating global top holders: {e}")
            await interaction.followup.send("❌ Error updating settings.", ephemeral=True)


class AFKGlobalSmartsModal(discord.ui.Modal):
    """Modal for global AFK smarts settings"""
    def __init__(self, user_id: int, guild_id: int):
        super().__init__(title="🔧 Global SMARTS")
        self.user_id = user_id
        self.guild_id = guild_id
        
        self.smartscore_input = discord.ui.TextInput(
            label="SMARTSCORE MIN",
            placeholder="Default minimum smart score (e.g., 50)",
            required=False,
            max_length=10
        )
        self.add_item(self.smartscore_input)
        
        self.top_holder_value_input = discord.ui.TextInput(
            label="Total TOP Holder Value (USD)",
            placeholder="Default min top holder value (e.g., 100000)",
            required=False,
            max_length=20
        )
        self.add_item(self.top_holder_value_input)
        
        self.min_kols_input = discord.ui.TextInput(
            label="KOLs # MIN",
            placeholder="Default minimum KOLs (e.g., 1)",
            required=False,
            max_length=10
        )
        self.add_item(self.min_kols_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            smartscore = float(self.smartscore_input.value) if self.smartscore_input.value.strip() else None
            top_holder_value = float(self.top_holder_value_input.value) if self.top_holder_value_input.value.strip() else None
            min_kols = int(self.min_kols_input.value) if self.min_kols_input.value.strip() else None
            
            await execute_query(
                """INSERT INTO afk_global_settings (user_id, default_min_smartscore, default_min_top_holder_value, default_min_kols, updated_at)
                   VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                   ON CONFLICT(user_id) DO UPDATE SET
                   default_min_smartscore = COALESCE(excluded.default_min_smartscore, default_min_smartscore),
                   default_min_top_holder_value = COALESCE(excluded.default_min_top_holder_value, default_min_top_holder_value),
                   default_min_kols = COALESCE(excluded.default_min_kols, default_min_kols),
                   updated_at = CURRENT_TIMESTAMP""",
                (self.user_id, smartscore, top_holder_value, min_kols)
            )
            
            # Update all channels with global_set=1 for this user
            await execute_query(
                """UPDATE afk_mode 
                   SET min_smartscore = COALESCE(?, min_smartscore),
                       min_top_holder_value = COALESCE(?, min_top_holder_value),
                       min_kols = COALESCE(?, min_kols),
                       updated_at = CURRENT_TIMESTAMP
                   WHERE user_id = ? AND global_set = 1""",
                (smartscore, top_holder_value, min_kols, self.user_id)
            )
            
            # Count affected channels
            affected = await fetch_one(
                "SELECT COUNT(*) as count FROM afk_mode WHERE user_id = ? AND global_set = 1",
                (self.user_id,)
            )
            affected_count = affected['count'] if affected else 0
            
            await interaction.followup.send(
                f"✅ **Global SMARTS Updated**\n\n"
                f"🧠 **Min Smart Score:** {smartscore or 'Not set'}\n"
                f"💎 **Min Top Holder Value:** {f'${top_holder_value:,.0f}' if top_holder_value else 'Not set'}\n"
                f"👑 **Min KOLs:** {min_kols or 'Not set'}\n\n"
                f"📢 **{affected_count} channel(s)** using global settings were updated.",
                ephemeral=True
            )
        except ValueError:
            await interaction.followup.send("❌ Invalid input.", ephemeral=True)
        except Exception as e:
            print(f"Error updating global smarts: {e}")
            await interaction.followup.send("❌ Error updating settings.", ephemeral=True)


class AFKGlobalDevModal(discord.ui.Modal):
    """Modal for global AFK dev settings"""
    def __init__(self, user_id: int, guild_id: int):
        super().__init__(title="🔧 Global DEV Settings")
        self.user_id = user_id
        self.guild_id = guild_id
        
        self.min_migr_rate_input = discord.ui.TextInput(
            label="Min Migr RATE%",
            placeholder="Default min migration rate % (e.g., 50)",
            required=False,
            max_length=10
        )
        self.add_item(self.min_migr_rate_input)
        
        self.dev_bundle_input = discord.ui.TextInput(
            label="Dev bundle (YES/NO)",
            placeholder="Default: Allow dev bundles? YES/NO",
            required=False,
            max_length=3
        )
        self.add_item(self.dev_bundle_input)
        
        self.lifestream_input = discord.ui.TextInput(
            label="LIFESTREAM (YES/NO)",
            placeholder="Default: Require livestream? YES/NO",
            required=False,
            max_length=3
        )
        self.add_item(self.lifestream_input)
        
        self.min_viewers_input = discord.ui.TextInput(
            label="MIN LIFESTREAM VIEWERS",
            placeholder="Default min livestream viewers (e.g., 10)",
            required=False,
            max_length=10
        )
        self.add_item(self.min_viewers_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            min_migr_rate = float(self.min_migr_rate_input.value) if self.min_migr_rate_input.value.strip() else None
            dev_bundle = self.dev_bundle_input.value.strip().upper() in ['YES', 'Y', '1', 'TRUE'] if self.dev_bundle_input.value.strip() else None
            lifestream = self.lifestream_input.value.strip().upper() in ['YES', 'Y', '1', 'TRUE'] if self.lifestream_input.value.strip() else None
            min_viewers = int(self.min_viewers_input.value) if self.min_viewers_input.value.strip() else None
            
            await execute_query(
                """INSERT INTO afk_global_settings (user_id, default_min_migr_rate, default_allow_dev_bundle, default_require_lifestream, default_min_lifestream_viewers, updated_at)
                   VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                   ON CONFLICT(user_id) DO UPDATE SET
                   default_min_migr_rate = COALESCE(excluded.default_min_migr_rate, default_min_migr_rate),
                   default_allow_dev_bundle = COALESCE(excluded.default_allow_dev_bundle, default_allow_dev_bundle),
                   default_require_lifestream = COALESCE(excluded.default_require_lifestream, default_require_lifestream),
                   default_min_lifestream_viewers = COALESCE(excluded.default_min_lifestream_viewers, default_min_lifestream_viewers),
                   updated_at = CURRENT_TIMESTAMP""",
                (self.user_id, min_migr_rate, dev_bundle, lifestream, min_viewers)
            )
            
            # Update all channels with global_set=1 for this user
            await execute_query(
                """UPDATE afk_mode 
                   SET min_migr_rate = COALESCE(?, min_migr_rate),
                       allow_dev_bundle = COALESCE(?, allow_dev_bundle),
                       require_lifestream = COALESCE(?, require_lifestream),
                       min_lifestream_viewers = COALESCE(?, min_lifestream_viewers),
                       updated_at = CURRENT_TIMESTAMP
                   WHERE user_id = ? AND global_set = 1""",
                (min_migr_rate, dev_bundle, lifestream, min_viewers, self.user_id)
            )
            
            # Count affected channels
            affected = await fetch_one(
                "SELECT COUNT(*) as count FROM afk_mode WHERE user_id = ? AND global_set = 1",
                (self.user_id,)
            )
            affected_count = affected['count'] if affected else 0
            
            await interaction.followup.send(
                f"✅ **Global DEV Settings Updated**\n\n"
                f"📊 **Min Migr Rate:** {f'{min_migr_rate}%' if min_migr_rate else 'Not set'}\n"
                f"📦 **Dev Bundle:** {'YES ✅' if dev_bundle else 'NO' if dev_bundle is not None else 'Not set'}\n"
                f"📺 **Livestream:** {'YES ✅' if lifestream else 'NO' if lifestream is not None else 'Not set'}\n"
                f"👀 **Min Viewers:** {min_viewers or 'Not set'}\n\n"
                f"📢 **{affected_count} channel(s)** using global settings were updated.",
                ephemeral=True
            )
        except ValueError:
            await interaction.followup.send("❌ Invalid input.", ephemeral=True)
        except Exception as e:
            print(f"Error updating global dev: {e}")
            await interaction.followup.send("❌ Error updating settings.", ephemeral=True)


class AFKSocialChannelSelectView(discord.ui.View):
    def __init__(self, afk_modes: list, guild: discord.Guild):
        super().__init__(timeout=300)
        self.afk_modes = afk_modes
        
        # Create select menu for channels
        options = []
        for mode in afk_modes[:25]:  # Discord limit of 25 options
            # Get real channel name
            channel = guild.get_channel(mode['channel_id'])
            channel_name = channel.name if channel else f"Unknown Channel ({mode['channel_id']})"
            
            # Show current social requirements
            social_reqs = []
            try:
                if mode['has_twitter']:
                    social_reqs.append("Twitter")
            except (KeyError, IndexError):
                pass
            try:
                if mode['has_telegram']:
                    social_reqs.append("Telegram")
            except (KeyError, IndexError):
                pass
            try:
                if mode['has_website']:
                    social_reqs.append("Website")
            except (KeyError, IndexError):
                pass
            social_text = ", ".join(social_reqs) if social_reqs else "None"
            
            options.append(discord.SelectOption(
                label=f"#{channel_name}",
                description=f"Current: {social_text}",
                value=str(mode['id'])
            ))
        
        select = discord.ui.Select(
            placeholder="Choose an AFK channel to configure social requirements...",
            options=options,
            row=0,
            custom_id="afk_social_channel_selector"
        )
        select.callback = self.channel_selected
        self.add_item(select)

    async def channel_selected(self, interaction: discord.Interaction):
        afk_id = int(interaction.data['values'][0])
        afk_mode = next((mode for mode in self.afk_modes if mode['id'] == afk_id), None)
        
        if afk_mode:
            social_view = AFKSocialSettingsView(afk_mode, interaction.guild)
            await interaction.response.send_message(
                f"🌐 **Configure Social Requirements for <#{afk_mode['channel_id']}>**\n\n"
                f"Select the social media requirements for this AFK channel:",
                view=social_view,
                ephemeral=True
            )
        else:
            await interaction.response.send_message("❌ AFK mode not found.", ephemeral=True)


class AFKSocialSettingsView(discord.ui.View):
    def __init__(self, afk_mode: dict, guild: discord.Guild):
        super().__init__(timeout=300)
        self.afk_mode = afk_mode
        self.guild = guild
        
        # Get current social requirements
        try:
            has_twitter = afk_mode['has_twitter']
        except (KeyError, IndexError):
            has_twitter = False
        try:
            has_telegram = afk_mode['has_telegram']
        except (KeyError, IndexError):
            has_telegram = False
        try:
            has_website = afk_mode['has_website']
        except (KeyError, IndexError):
            has_website = False
        
        # Twitter requirement selector
        twitter_options = [
            discord.SelectOption(
                label="Require Twitter",
                description="Only buy tokens that have Twitter presence",
                value="twitter_yes",
                emoji="🐦",
                default=has_twitter
            ),
            discord.SelectOption(
                label="Don't require Twitter",
                description="Buy tokens regardless of Twitter presence",
                value="twitter_no",
                emoji="❌",
                default=not has_twitter
            )
        ]
        
        self.twitter_select = discord.ui.Select(
            placeholder="Twitter Requirement",
            options=twitter_options,
            row=0,
            custom_id="twitter_requirement"
        )
        self.twitter_select.callback = self.twitter_selected
        self.add_item(self.twitter_select)
        
        # Telegram requirement selector
        telegram_options = [
            discord.SelectOption(
                label="Require Telegram",
                description="Only buy tokens that have Telegram presence",
                value="telegram_yes",
                emoji="📱",
                default=has_telegram
            ),
            discord.SelectOption(
                label="Don't require Telegram",
                description="Buy tokens regardless of Telegram presence",
                value="telegram_no",
                emoji="❌",
                default=not has_telegram
            )
        ]
        
        self.telegram_select = discord.ui.Select(
            placeholder="Telegram Requirement",
            options=telegram_options,
            row=1,
            custom_id="telegram_requirement"
        )
        self.telegram_select.callback = self.telegram_selected
        self.add_item(self.telegram_select)
        
        # Website requirement selector
        website_options = [
            discord.SelectOption(
                label="Require Website",
                description="Only buy tokens that have website presence",
                value="website_yes",
                emoji="🌐",
                default=has_website
            ),
            discord.SelectOption(
                label="Don't require Website",
                description="Buy tokens regardless of website presence",
                value="website_no",
                emoji="❌",
                default=not has_website
            )
        ]
        
        self.website_select = discord.ui.Select(
            placeholder="Website Requirement",
            options=website_options,
            row=2,
            custom_id="website_requirement"
        )
        self.website_select.callback = self.website_selected
        self.add_item(self.website_select)
        
        # Save button
        self.save_button = discord.ui.Button(
            label="💾 Save Settings",
            style=discord.ButtonStyle.success,
            row=3,
            custom_id="save_social_settings"
        )
        self.save_button.callback = self.save_settings
        self.add_item(self.save_button)
        
        # Cancel button
        self.cancel_button = discord.ui.Button(
            label="❌ Cancel",
            style=discord.ButtonStyle.danger,
            row=3,
            custom_id="cancel_social_settings"
        )
        self.cancel_button.callback = self.cancel_settings
        self.add_item(self.cancel_button)
        
        # Store current selections
        self.current_twitter = has_twitter
        self.current_telegram = has_telegram
        self.current_website = has_website
    
    async def twitter_selected(self, interaction: discord.Interaction):
        self.current_twitter = interaction.data['values'][0] == "twitter_yes"
        await interaction.response.defer(ephemeral=True)
    
    async def telegram_selected(self, interaction: discord.Interaction):
        self.current_telegram = interaction.data['values'][0] == "telegram_yes"
        await interaction.response.defer(ephemeral=True)
    
    async def website_selected(self, interaction: discord.Interaction):
        self.current_website = interaction.data['values'][0] == "website_yes"
        await interaction.response.defer(ephemeral=True)
    
    async def save_settings(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Update database
            try:
                afk_id = self.afk_mode['id']
            except (KeyError, IndexError):
                afk_id = None
            
            if afk_id:
                await execute_query(
                    "UPDATE afk_mode SET has_twitter = ?, has_telegram = ?, has_website = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (self.current_twitter, self.current_telegram, self.current_website, afk_id)
                )
            
            # Success message
            social_reqs = []
            if self.current_twitter:
                social_reqs.append("🐦 Twitter")
            if self.current_telegram:
                social_reqs.append("📱 Telegram")
            if self.current_website:
                social_reqs.append("🌐 Website")
            
            social_text = ", ".join(social_reqs) if social_reqs else "None"
            
            try:
                channel_id = self.afk_mode['channel_id']
            except (KeyError, IndexError):
                channel_id = "Unknown"
            
            await interaction.followup.send(
                f"✅ **Social Requirements Updated**\n\n"
                f"📺 **Channel:** <#{channel_id}>\n"
                f"🌐 **Required Socials:** {social_text}\n\n"
                f"AFK mode will only buy tokens that meet these social media requirements.",
                ephemeral=True
            )
            
        except Exception as e:
            print(f"Error updating social requirements: {e}")
            await interaction.followup.send("❌ Error updating social requirements. Please try again.", ephemeral=True)
    
    async def cancel_settings(self, interaction: discord.Interaction):
        await interaction.response.send_message("❌ Social requirements configuration cancelled.", ephemeral=True)


class AFKSocialSettingsModal(discord.ui.Modal):
    def __init__(self, afk_mode: dict):
        super().__init__(title=f"Social Requirements - #{afk_mode['channel_id']}")
        self.afk_mode = afk_mode
        
        # Twitter requirement
        has_twitter = afk_mode['has_twitter'] if afk_mode['has_twitter'] is not None else False
        self.twitter_input = discord.ui.TextInput(
            label="Require Twitter? (yes/no)",
            placeholder="Enter 'yes' to require Twitter presence, 'no' to disable",
            required=True,
            max_length=3,
            default="yes" if has_twitter else "no"
        )
        self.add_item(self.twitter_input)
        
        # Telegram requirement
        has_telegram = afk_mode['has_telegram'] if afk_mode['has_telegram'] is not None else False
        self.telegram_input = discord.ui.TextInput(
            label="Require Telegram? (yes/no)",
            placeholder="Enter 'yes' to require Telegram presence, 'no' to disable",
            required=True,
            max_length=3,
            default="yes" if has_telegram else "no"
        )
        self.add_item(self.telegram_input)
        
        # Website requirement
        has_website = afk_mode['has_website'] if afk_mode['has_website'] is not None else False
        self.website_input = discord.ui.TextInput(
            label="Require Website? (yes/no)",
            placeholder="Enter 'yes' to require website presence, 'no' to disable",
            required=True,
            max_length=3,
            default="yes" if has_website else "no"
        )
        self.add_item(self.website_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Parse social requirements
            has_twitter = self.twitter_input.value.lower().strip() in ['yes', 'y', 'true', '1']
            has_telegram = self.telegram_input.value.lower().strip() in ['yes', 'y', 'true', '1']
            has_website = self.website_input.value.lower().strip() in ['yes', 'y', 'true', '1']
            
            # Update database
            try:
                afk_id = self.afk_mode['id']
            except (KeyError, IndexError):
                afk_id = None
            
            if afk_id:
                await execute_query(
                    "UPDATE afk_mode SET has_twitter = ?, has_telegram = ?, has_website = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (has_twitter, has_telegram, has_website, afk_id)
                )
            
            # Success message
            social_reqs = []
            if has_twitter:
                social_reqs.append("🐦 Twitter")
            if has_telegram:
                social_reqs.append("📱 Telegram")
            if has_website:
                social_reqs.append("🌐 Website")
            
            social_text = ", ".join(social_reqs) if social_reqs else "None"
            
            try:
                channel_id = self.afk_mode['channel_id']
            except (KeyError, IndexError):
                channel_id = "Unknown"
            
            await interaction.followup.send(
                f"✅ **Social Requirements Updated**\n\n"
                f"📺 **Channel:** <#{channel_id}>\n"
                f"🌐 **Required Socials:** {social_text}\n\n"
                f"AFK mode will only buy tokens that meet these social media requirements.",
                ephemeral=True
            )
            
        except Exception as e:
            print(f"Error updating social requirements: {e}")
            await interaction.followup.send("❌ Error updating social requirements. Please try again.", ephemeral=True)
