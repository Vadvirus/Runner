import logging

from app.db import (
     fetch_one, fetch_all, insert_swap_db, get_token_symbol
)
from app.discord.views.AFKSettingsView import AFKDMSettingsView
from app.solana_utils import get_token_decimals
from app.trading.main_ultra import swap, fetch_balances
from app.shared_config import SOL_LAMPORTS, DEV_MODE
from app.discord.create_referral import get_ref_pubkey_by_guild_id
from app.discord.config import REF_ACCOUNT

logger = logging.getLogger(__name__)

def parse_analysis(analysis_text: str):
    import re
    data = {}

    for line in analysis_text.splitlines():
        if "↳" in line.upper():
            top_line = line.strip()
            if top_line:
                values = re.findall(r'↳([\d.]+)%', top_line)
                if len(values) == 4:
                    data["top1"], data["top3"], data["top10"], data["top30"] = map(float, values)
                    break

    # Transaction count
    txn_pattern = re.search(r"TXN:\s*(\d+)", analysis_text)
    if txn_pattern:
        data["txn_count"] = int(txn_pattern.group(1))

    # Holders count
    holders_pattern = re.search(r"HOLDERS:\s*(\d+)", analysis_text)
    if holders_pattern:
        data["holders_count"] = int(holders_pattern.group(1))

    # Total top holder value
    total_value_pattern = re.search(r"TOTAL TOP HOLDER VALUE:\s*\$([\d\.,KMB]+)", analysis_text)
    if total_value_pattern:
        data["total_top_holder_value"] = total_value_pattern.group(1)

    # Smart score
    smart_score_pattern = re.search(r"SMART SCORE:\s*<b>(\d+)/30", analysis_text)
    if smart_score_pattern:
        data["smart_score"] = int(smart_score_pattern.group(1))

    # KOLs spotted
    kols_pattern = re.search(r"KOLs SPOTTED:\s*(\d+)", analysis_text)
    if kols_pattern:
        data["kols_spotted"] = int(kols_pattern.group(1))

    # Migration rate
    migrate_pattern = re.search(r"RATE:\s*<b>([\d\.]+)%", analysis_text)
    if migrate_pattern:
        data["migrate_rate"] = float(migrate_pattern.group(1))

    # Dev bundle (YES/NO)
    dev_bundle_pattern = re.search(r"DEV BUNDLE:\s*<b>(YES|NO)</b>", analysis_text, re.IGNORECASE)
    if dev_bundle_pattern:
        data["dev_bundle"] = dev_bundle_pattern.group(1).upper()

    # Livestream (YES/NO + optional count)
    livestream_pattern = re.search(r"LIVESTREAM:\s*<b>(YES|NO)</b>", analysis_text, re.IGNORECASE)
    if livestream_pattern:
        data["livestream"] = livestream_pattern.group(1).upper()
        # Optional count if YES
        if data["livestream"] == "YES":
            count_pattern = re.search(r"LIVESTREAM COUNT:\s*(\d+)", analysis_text)
            if count_pattern:
                data["livestream_count"] = int(count_pattern.group(1))

    return data

# AFK Mode Functions

async def run_full_token_analysis(token_mint: str):
    """
    Run full analysis on a token and return comprehensive data.
    
    Args:
        token_mint: The token mint address
        
    Returns:
        dict: Dictionary containing analysis data with keys:
            - metaplex: Token metadata
            - market_cap: Market capitalization in USD
            - price_token_usd: Token price in USD
            - token_data_supply: Token supply data
            - data_message_dev: Developer analysis message
            - dev_wallet: Developer wallet address
            - dev_data_values: Developer data values
            - top_result: Top holders analysis
            - full_analysis: Complete formatted analysis report
        Returns None if analysis fails
    """
    try:
        from app.metaplex import get_metaplex
        from app.commandsUtils.dev import parsing_dev_data
        from app.commandsUtils.top import run_top_holder_parsing_by_solscan
        from app.solana_utils import getTokenSupply, get_token_price
        from app.discord.utils import get_full_report_text
        
        # Get metaplex data
        metaplex = get_metaplex(token_mint)
        if not metaplex:
            print(f"⚠️ Could not get metaplex data for token {token_mint}")
            return None
        
        # Get token supply and price
        token_data_supply = await getTokenSupply(token_mint)
        price_token_usd, market_cap = await get_token_price("solana", token_mint)
        
        # Get dev data
        data_message_dev, dev_wallet, dev_data_values = await parsing_dev_data(
            metaplex, token_mint, token_data_supply, True, True, price_token_usd
        )
        
        # Get top holders data
        top_result = await run_top_holder_parsing_by_solscan(metaplex, token_mint, dev_wallet)
        
        # Generate full report
        full_analysis = await get_full_report_text(data_message_dev, top_result, token_mint, False)

        
        data = parse_analysis(full_analysis)
        return data
    except Exception as e:
        print(f"⚠️ Error running full analysis: {e}")
        return None


async def send_afk_notification(user_id: int, message: str, view=None):
    """Send DM notification to user about AFK buy status"""
    try:
        from app.discord.utils import get_discord_bot
        bot = get_discord_bot()
        if bot:
            user = await bot.fetch_user(user_id)
            if user:
                if view:
                    await user.send(message, view=view)
                else:
                    await user.send(message)
    except Exception as e:
        print(f"⚠️ Could not send DM notification to user {user_id}: {e}")

async def process_afk_buy(message, token_mint: str):
    """Process automatic buy for AFK mode when token mint is detected"""
    try:
        channel_id = message.channel.id
        guild_id = message.guild.id if message.guild else None
        
        if not guild_id:
            return
        
        # Get all active AFK modes for this channel
        afk_users_raw = await fetch_all(
            "SELECT * FROM afk_mode WHERE guild_id = ? AND channel_id = ? AND is_active = 1",
            (guild_id, channel_id)
        )
        # Convert sqlite3.Row objects to dicts
        afk_users = [dict(row) for row in afk_users_raw]
        
        if not afk_users:
            return
        
        # Run full analysis to get comprehensive token data
        analysis_data = await run_full_token_analysis(token_mint)
        if not analysis_data:
            print(f"⚠️ Could not complete analysis for token {token_mint}, continuing with AFK processing")
        
        print(f"🔍 AFK mode detected token mint {token_mint} in channel {channel_id}, processing {len(afk_users)} users")
        
        # Process each AFK user
        for afk_user in afk_users:
            try:
                user_id = afk_user['user_id']
                buy_amount = afk_user['buy_amount']
                
                # Get user's trading wallet
                user_row_raw = await fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
                if not user_row_raw or not user_row_raw['trading_wallet']:
                    print(f"⚠️ User {user_id} has no trading wallet, skipping AFK buy")
                    continue
                
                # Convert to dict
                user_row = dict(user_row_raw)
                
                # Check if any requirements are set that need market data
                needs_market_check = any([
                    afk_user.get('min_market_cap'),
                    afk_user.get('max_market_cap'),
                    afk_user.get('volume_24h'),
                    afk_user.get('min_transactions'),
                    afk_user.get('min_holders'),
                    afk_user.get('max_top1_holder_pct'),
                    afk_user.get('max_top3_holders_pct'),
                    afk_user.get('max_top10_holders_pct'),
                    afk_user.get('max_top30_holders_pct'),
                    afk_user.get('min_smartscore'),
                    afk_user.get('min_top_holder_value'),
                    afk_user.get('min_kols'),
                ])

                if needs_market_check:
                    try:
                        from app.solana_utils import get_token_market_data
                        market_data = await get_token_market_data(token_mint)
                        
                        # Extract market data
                        market_cap = market_data.get('marketCap', 0)
                        volume_24h = market_data.get('volume', {}).get('h24', 0)
                        socials = market_data.get('info', {}).get('socials', [])
                        websites = market_data.get('info', {}).get('websites', [])
                        
                        # Get holder data if available from analysis_data
                        holders_count = 0
                        transactions_count = 0
                        top_holders_data = {}
                        
                        if analysis_data:
                            holders_count = analysis_data.get('holders_count', 0)
                            transactions_count = analysis_data.get('transactions_count', 0)
                            top_holders_data = analysis_data.get('top_holders', {})
                        
                        # === BASICS CHECKS ===
                        # Check min market cap
                        if afk_user.get('min_market_cap') and market_cap < afk_user['min_market_cap']:
                            print(f"⚠️ Token {token_mint} market cap ${market_cap:,.0f} below minimum ${afk_user['min_market_cap']:,.0f} for user {user_id}")
                            afk_mode_id = afk_user.get('id')
                            settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                            
                            await send_afk_notification(user_id, 
                                f"⚠️ **AFK Buy Skipped - Min Market Cap**\n\n"
                                f"🏷️ **Token:** `{token_mint}`\n"
                                f"📺 **Channel:** <#{channel_id}>\n"
                                f"📊 **Current MCAP:** ${market_cap:,.0f}\n"
                                f"📊 **Your Min MCAP:** ${afk_user['min_market_cap']:,.0f}\n\n"
                                f"Token doesn't meet your minimum market cap requirement.",
                                view=settings_view
                            )
                            continue
                        
                        # Check max market cap
                        if afk_user.get('max_market_cap') and market_cap > afk_user['max_market_cap']:
                            print(f"⚠️ Token {token_mint} market cap ${market_cap:,.0f} exceeds maximum ${afk_user['max_market_cap']:,.0f} for user {user_id}")
                            afk_mode_id = afk_user.get('id')
                            settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                            
                            await send_afk_notification(user_id,
                                f"⚠️ **AFK Buy Skipped - Max Market Cap**\n\n"
                                f"🏷️ **Token:** `{token_mint}`\n"
                                f"📺 **Channel:** <#{channel_id}>\n"
                                f"📊 **Current MCAP:** ${market_cap:,.0f}\n"
                                f"📊 **Your Max MCAP:** ${afk_user['max_market_cap']:,.0f}\n\n"
                                f"Token exceeds your maximum market cap limit.",
                                view=settings_view
                            )
                            continue
                        
                        # === ACTIVITY CHECKS ===
                        # Check volume 24h
                        if afk_user.get('volume_24h') and volume_24h < afk_user['volume_24h']:
                            print(f"⚠️ Token {token_mint} 24h volume ${volume_24h:,.0f} below minimum ${afk_user['volume_24h']:,.0f} for user {user_id}")
                            afk_mode_id = afk_user.get('id')
                            settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                            
                            await send_afk_notification(user_id,
                                f"⚠️ **AFK Buy Skipped - Low Volume**\n\n"
                                f"🏷️ **Token:** `{token_mint}`\n"
                                f"📺 **Channel:** <#{channel_id}>\n"
                                f"📈 **Current 24h Volume:** ${volume_24h:,.0f}\n"
                                f"📈 **Your Min Volume:** ${afk_user['volume_24h']:,.0f}\n\n"
                                f"Token's 24h trading volume is below your minimum requirement.",
                                view=settings_view
                            )
                            continue
                        
                        # Check transactions count
                        if afk_user.get('min_transactions') and transactions_count < afk_user['min_transactions']:
                            print(f"⚠️ Token {token_mint} transactions {transactions_count} below minimum {afk_user['min_transactions']} for user {user_id}")
                            afk_mode_id = afk_user.get('id')
                            settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                            
                            await send_afk_notification(user_id,
                                f"⚠️ **AFK Buy Skipped - Low Transactions**\n\n"
                                f"🏷️ **Token:** `{token_mint}`\n"
                                f"📺 **Channel:** <#{channel_id}>\n"
                                f"🔄 **Current Transactions:** {transactions_count}\n"
                                f"🔄 **Your Min Transactions:** {afk_user['min_transactions']}\n\n"
                                f"Token doesn't have enough transaction activity.",
                                view=settings_view
                            )
                            continue
                        
                        # Check holders count
                        if afk_user.get('min_holders') and holders_count < afk_user['min_holders']:
                            print(f"⚠️ Token {token_mint} holders {holders_count} below minimum {afk_user['min_holders']} for user {user_id}")
                            afk_mode_id = afk_user.get('id')
                            settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                            
                            await send_afk_notification(user_id,
                                f"⚠️ **AFK Buy Skipped - Low Holders**\n\n"
                                f"🏷️ **Token:** `{token_mint}`\n"
                                f"📺 **Channel:** <#{channel_id}>\n"
                                f"👥 **Current Holders:** {holders_count}\n"
                                f"👥 **Your Min Holders:** {afk_user['min_holders']}\n\n"
                                f"Token doesn't have enough holders.",
                                view=settings_view
                            )
                            continue
                        
                        # === TOP HOLDERS CHECKS ===
                        if top_holders_data:
                            top1_pct = top_holders_data.get('top1_pct', 0)
                            top3_pct = top_holders_data.get('top3_pct', 0)
                            top10_pct = top_holders_data.get('top10_pct', 0)
                            top30_pct = top_holders_data.get('top30_pct', 0)
                            
                            if afk_user.get('max_top1_holder_pct') and top1_pct > afk_user['max_top1_holder_pct']:
                                print(f"⚠️ Token {token_mint} top 1 holder {top1_pct:.2f}% exceeds maximum {afk_user['max_top1_holder_pct']:.2f}% for user {user_id}")
                                afk_mode_id = afk_user.get('id')
                                settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                                
                                await send_afk_notification(user_id,
                                    f"⚠️ **AFK Buy Skipped - Top Holder Too Large**\n\n"
                                    f"🏷️ **Token:** `{token_mint}`\n"
                                    f"📺 **Channel:** <#{channel_id}>\n"
                                    f"👤 **Top 1 Holder:** {top1_pct:.2f}%\n"
                                    f"👤 **Your Max:** {afk_user['max_top1_holder_pct']:.2f}%\n\n"
                                    f"Top holder owns too much of the token supply.",
                                    view=settings_view
                                )
                                continue
                            
                            if afk_user.get('max_top3_holders_pct') and top3_pct > afk_user['max_top3_holders_pct']:
                                print(f"⚠️ Token {token_mint} top 3 holders {top3_pct:.2f}% exceeds maximum {afk_user['max_top3_holders_pct']:.2f}% for user {user_id}")
                                afk_mode_id = afk_user.get('id')
                                settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                                
                                await send_afk_notification(user_id,
                                    f"⚠️ **AFK Buy Skipped - Top 3 Holders Too Large**\n\n"
                                    f"🏷️ **Token:** `{token_mint}`\n"
                                    f"📺 **Channel:** <#{channel_id}>\n"
                                    f"👥 **Top 3 Holders:** {top3_pct:.2f}%\n"
                                    f"👥 **Your Max:** {afk_user['max_top3_holders_pct']:.2f}%\n\n"
                                    f"Top 3 holders own too much of the token supply.",
                                    view=settings_view
                                )
                                continue
                            
                            if afk_user.get('max_top10_holders_pct') and top10_pct > afk_user['max_top10_holders_pct']:
                                print(f"⚠️ Token {token_mint} top 10 holders {top10_pct:.2f}% exceeds maximum {afk_user['max_top10_holders_pct']:.2f}% for user {user_id}")
                                afk_mode_id = afk_user.get('id')
                                settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                                
                                await send_afk_notification(user_id,
                                    f"⚠️ **AFK Buy Skipped - Top 10 Holders Too Large**\n\n"
                                    f"🏷️ **Token:** `{token_mint}`\n"
                                    f"📺 **Channel:** <#{channel_id}>\n"
                                    f"👥 **Top 10 Holders:** {top10_pct:.2f}%\n"
                                    f"👥 **Your Max:** {afk_user['max_top10_holders_pct']:.2f}%\n\n"
                                    f"Top 10 holders own too much of the token supply.",
                                    view=settings_view
                                )
                                continue
                            
                            if afk_user.get('max_top30_holders_pct') and top30_pct > afk_user['max_top30_holders_pct']:
                                print(f"⚠️ Token {token_mint} top 30 holders {top30_pct:.2f}% exceeds maximum {afk_user['max_top30_holders_pct']:.2f}% for user {user_id}")
                                afk_mode_id = afk_user.get('id')
                                settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                                
                                await send_afk_notification(user_id,
                                    f"⚠️ **AFK Buy Skipped - Top 30 Holders Too Large**\n\n"
                                    f"🏷️ **Token:** `{token_mint}`\n"
                                    f"📺 **Channel:** <#{channel_id}>\n"
                                    f"👥 **Top 30 Holders:** {top30_pct:.2f}%\n"
                                    f"👥 **Your Max:** {afk_user['max_top30_holders_pct']:.2f}%\n\n"
                                    f"Top 30 holders own too much of the token supply.",
                                    view=settings_view
                                )
                                continue
                        
                        # === SMARTS CHECKS ===
                        if analysis_data:
                            smartscore = analysis_data.get('smartscore', 0)
                            total_top_holder_value = analysis_data.get('total_top_holder_value', 0)
                            kols_count = analysis_data.get('kols_count', 0)
                            
                            if afk_user.get('min_smartscore') and smartscore < afk_user['min_smartscore']:
                                print(f"⚠️ Token {token_mint} smartscore {smartscore} below minimum {afk_user['min_smartscore']} for user {user_id}")
                                afk_mode_id = afk_user.get('id')
                                settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                                
                                await send_afk_notification(user_id,
                                    f"⚠️ **AFK Buy Skipped - Low Smart Score**\n\n"
                                    f"🏷️ **Token:** `{token_mint}`\n"
                                    f"📺 **Channel:** <#{channel_id}>\n"
                                    f"🧠 **Current Smart Score:** {smartscore}\n"
                                    f"🧠 **Your Min Score:** {afk_user['min_smartscore']}\n\n"
                                    f"Token doesn't meet your minimum smart money score requirement.",
                                    view=settings_view
                                )
                                continue
                            
                            if afk_user.get('min_top_holder_value') and total_top_holder_value < afk_user['min_top_holder_value']:
                                print(f"⚠️ Token {token_mint} top holder value ${total_top_holder_value:,.0f} below minimum ${afk_user['min_top_holder_value']:,.0f} for user {user_id}")
                                afk_mode_id = afk_user.get('id')
                                settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                                
                                await send_afk_notification(user_id,
                                    f"⚠️ **AFK Buy Skipped - Low Top Holder Value**\n\n"
                                    f"🏷️ **Token:** `{token_mint}`\n"
                                    f"📺 **Channel:** <#{channel_id}>\n"
                                    f"💎 **Current Value:** ${total_top_holder_value:,.0f}\n"
                                    f"💎 **Your Min Value:** ${afk_user['min_top_holder_value']:,.0f}\n\n"
                                    f"Top holders' portfolio value is below your minimum requirement.",
                                    view=settings_view
                                )
                                continue
                            
                            if afk_user.get('min_kols') and kols_count < afk_user['min_kols']:
                                print(f"⚠️ Token {token_mint} KOLs count {kols_count} below minimum {afk_user['min_kols']} for user {user_id}")
                                afk_mode_id = afk_user.get('id')
                                settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                                
                                await send_afk_notification(user_id,
                                    f"⚠️ **AFK Buy Skipped - Low KOLs Count**\n\n"
                                    f"🏷️ **Token:** `{token_mint}`\n"
                                    f"📺 **Channel:** <#{channel_id}>\n"
                                    f"👑 **Current KOLs:** {kols_count}\n"
                                    f"👑 **Your Min KOLs:** {afk_user['min_kols']}\n\n"
                                    f"Not enough Key Opinion Leaders (KOLs) are holding this token.",
                                    view=settings_view
                                )
                                continue
                            
                    except Exception as e:
                        print(f"⚠️ Could not check token requirements for {token_mint}: {e}")
                        # Continue with buy if can't check requirements
                
                # === MULTIPLE BUYS CHECK ===
                # Check if user already bought this token (if multiple buys not allowed)
                if not afk_user.get('allow_multiple_buys', False):
                    # Check if user already has a swap for this token
                    existing_tx = await fetch_one(
                        "SELECT rowid FROM swaps WHERE user_id = ? AND token_address = ? AND swap_type = 'BUY'",
                        (user_id, str(token_mint))
                    )
                    if existing_tx:
                        print(f"⚠️ User {user_id} already bought token {token_mint}, multiple buys not allowed")
                        afk_mode_id = afk_user.get('id')
                        settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                        
                        await send_afk_notification(user_id,
                            f"⚠️ **AFK Buy Skipped - Already Owned**\n\n"
                            f"🏷️ **Token:** `{token_mint}`\n"
                            f"📺 **Channel:** <#{channel_id}>\n\n"
                            f"You already own this token. Multiple buys are disabled for this channel.\n"
                            f"Use `/trading` → 🤖AFK SETTINGS to enable multiple buys.",
                            view=settings_view
                        )
                        continue
                else:
                    # Check max multiple buys limit
                    max_buys = afk_user.get('max_multiple_buys', 3)
                    existing_tx_count = await fetch_one(
                        "SELECT COUNT(*) as count FROM swaps WHERE user_id = ? AND token_address = ? AND swap_type = 'BUY'",
                        (user_id, str(token_mint))
                    )
                    if existing_tx_count and existing_tx_count['count'] >= max_buys:
                        print(f"⚠️ User {user_id} reached max buys limit ({max_buys}) for token {token_mint}")
                        # Create settings view for this specific channel
                        afk_mode_id = afk_user.get('id')
                        settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                        
                        await send_afk_notification(user_id,
                            f"⚠️ **AFK Buy Skipped - Max Buys Reached**\n\n"
                            f"🏷️ **Token:** `{token_mint}`\n"
                            f"📺 **Channel:** <#{channel_id}>\n"
                            f"🔢 **Your Limit:** {max_buys} buys\n\n"
                            f"You've reached the maximum number of buys for this token.",
                            view=settings_view
                        )
                        continue
                
                # Check balance
                balance = await fetch_balances(user_row['trading_wallet'])
                balance_sol = balance.get('SOL', {}).get('uiAmount', 0)
                
                if balance_sol < buy_amount:
                    print(f"⚠️ User {user_id} has insufficient balance ({balance_sol} SOL) for AFK buy ({buy_amount} SOL)")
                    afk_mode_id = afk_user.get('id')
                    settings_view = AFKDMSettingsView(user_id, guild_id, channel_id, afk_mode_id)
                    
                    await send_afk_notification(user_id,
                        f"⚠️ **AFK Buy Skipped - Insufficient Balance**\n\n"
                        f"🏷️ **Token:** `{token_mint}`\n"
                        f"📺 **Channel:** <#{channel_id}>\n"
                        f"💰 **Required:** {buy_amount} SOL\n"
                        f"💰 **Your Balance:** {balance_sol:.4f} SOL\n\n"
                        f"Please add more SOL to your trading wallet to continue AFK buying.",
                        view=settings_view
                    )
                    continue
                
                # Execute buy
                print(f"💰 Executing AFK buy for user {user_id}: {buy_amount} SOL of {token_mint}")
                
                username = user_row.get('username', f"User_{user_id}")
                
                # Get ref account based on guild
                ref_account = REF_ACCOUNT
                try:
                    ref_account = await get_ref_pubkey_by_guild_id(str(guild_id))
                except Exception as e:
                    print(f"Error getting ref account: {e}")
                    ref_account = REF_ACCOUNT
                
                # Get token symbol and decimals
                token_symbol = await get_token_symbol(token_mint)
                token_decimals = await get_token_decimals(token_mint)
                
                # Apply DEV_MODE adjustment if needed
                amount_float = buy_amount
                if DEV_MODE:
                    amount_float = amount_float / 100
                
                # Convert to lamports
                amount_lamports = int(amount_float * SOL_LAMPORTS)
                
                # Get slippage and tip from AFK settings (defaults if not set)
                slippage_bps = int((afk_user.get('slippage', 10) or 10) * 100)  # Convert % to basis points (10% = 1000 bps)
                tip_lamports = int((afk_user.get('tip', 0) or 0) * SOL_LAMPORTS) if afk_user.get('tip') else 0
                
                # Execute swap
                signature, error, inputAmount, outputAmount = await swap(
                    amount_lamports, 'buy', user_row['trading_wallet'], token_mint, slippage_bps, ref_account, tip_lamports
                )
                
                if error is None:
                    print(f"✅ AFK buy successful for user {user_id}: {signature}")
                    
                    # Calculate amounts for display and logging
                    execute_balance_sol = int(inputAmount) / (10 ** 9)
                    totalOutputAmount = float(int(outputAmount) / (10 ** token_decimals))
                    
                    # Get updated balance
                    after_buy_balance = await fetch_balances(user_row['trading_wallet'])
                    sol_balance_ui = float(after_buy_balance['SOL']['uiAmount'])
                    
                    # Log to database
                    try:
                        await insert_swap_db(
                            user_id,
                            username,
                            str(token_mint),
                            token_symbol,
                            "BUY",
                            inputAmount,
                            outputAmount,
                            float(balance_sol),
                            float(sol_balance_ui),
                            float(slippage_bps),  # Use actual slippage from AFK settings
                            str(signature),
                            guild_id,
                            ref_account
                        )
                    except Exception as e:
                        print(f"⚠️ Failed to log AFK buy to database: {e}")
                    
                    # Check if profit threshold is set and create sell limit order
                    profit_threshold = afk_user.get('profit_threshold')
                    if profit_threshold and profit_threshold > 0:
                        try:
                            await create_afk_sell_limit_order(
                                user_id, username, token_mint, token_symbol, 
                                totalOutputAmount, profit_threshold, guild_id, ref_account
                            )
                        except Exception as e:
                            print(f"⚠️ Failed to create AFK sell limit order for user {user_id}: {e}")
                    
                    # Notify user via DM with trade buttons
                    from app.discord.views.TradeView import TradeView
                    await send_afk_notification(user_id,
                        f"🤖 **AFK Buy Executed**\n\n"
                        f"💰 **Amount:** {buy_amount} SOL\n"
                        f"🏷️ **Token:** `{token_mint}`\n"
                        f"📺 **Channel:** <#{channel_id}>\n"
                        f"🔗 **Transaction:** https://solscan.io/tx/{signature}\n\n"
                        f"Your AFK mode is still active and will continue buying.",
                        view=TradeView(token_mint=token_mint, trade_buttons=True, settings=True)
                    )
                else:
                    print(f"❌ AFK buy failed for user {user_id}: {error}")
                    await send_afk_notification(user_id,
                        f"❌ **AFK Buy Failed**\n\n"
                        f"🏷️ **Token:** `{token_mint}`\n"
                        f"📺 **Channel:** <#{channel_id}>\n"
                        f"⚠️ **Error:** {error}\n\n"
                        f"Your AFK mode is still active and will try again with the next token."
                    )
                    
            except Exception as e:
                print(f"❌ Error processing AFK buy for user {afk_user['user_id']}: {e}")
                continue
                
    except Exception as e:
        print(f"❌ Error in process_afk_buy: {e}")
