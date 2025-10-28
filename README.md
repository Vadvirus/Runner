# Runner Discord Bot - AFK Trading Feature

A Discord bot that enables automated cryptocurrency trading on Solana with intelligent token filtering and risk management.

## Overview

**Runner** is a Discord bot designed for automated token trading. The AFK (Away From Keyboard) feature monitors specified channels for token announcements and automatically executes trades based on customizable criteria.

## Key Features

### 🤖 Automated Trading
- Monitors Discord channels for token mint addresses
- Executes automatic buys when tokens meet your criteria
- DM notifications for all trade activities
- Multiple buy support with configurable limits

### 📊 Token Filtering

**Basic Settings**
- Configurable buy amounts
- Min/max market cap thresholds
- Custom slippage and tip settings

**Activity Requirements**
- 24-hour volume minimums
- Minimum transaction counts
- Minimum holder requirements

**Holder Distribution Checks**
- Top 1/3/10/30 holder percentage limits
- Prevents concentrated token ownership risks

**Smart Money Analysis**
- Minimum smart score requirements
- Top holder portfolio value filtering
- KOL (Key Opinion Leader) tracking

**Developer Checks**
- Migration rate minimums
- Dev bundle detection
- Livestream requirements

**Social Requirements**
- Twitter verification
- Telegram community checks
- Website verification

### 🎯 Settings Management

**Global Settings**
- Set default parameters for all new AFK channels
- Apply consistent criteria across multiple servers

**Channel-Specific Settings**
- Override global settings per channel
- Independent configurations for different sources

### 💾 Database Structure

- **users**: User profiles and wallet management
- **swaps**: Complete transaction history
- **afk_mode**: Channel-specific AFK configurations
- **afk_global_settings**: User default preferences

## Project Structure

```
app/
├── db.py                          # Database management & queries
└── discord/
    ├── trading.py                 # Core AFK trading logic & filters
    └── views/
        ├── AFKSettingsView.py     # Settings UI components
        └── SettingsView.py        # Main settings menu
```

## How It Works

1. **Setup**: User configures AFK mode for a Discord channel via `/trading` command
2. **Monitoring**: Bot watches configured channels for token mint addresses
3. **Analysis**: When detected, bot analyzes token against user's criteria
4. **Filtering**: Checks market cap, volume, holders, smart money metrics, etc.
5. **Execution**: If all criteria pass, automatically executes the trade
6. **Notification**: Sends DM with trade results and quick action buttons

## Technology Stack

- **Discord.py** - Discord bot framework
- **aiosqlite** - Async SQLite database
- **Solana** - Blockchain integration for trading

## Safety Features

- Insufficient balance protection
- Maximum buy limits per token
- Duplicate purchase prevention (configurable)
- Real-time balance verification
- Comprehensive error handling and notifications

---

*Runner Bot - Automate your Solana token trading with confidence*

