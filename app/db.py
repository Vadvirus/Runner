import aiosqlite
from app.metaplex import get_metaplex
from app.shared_config import KOL_DATABASE_PATH

# Global database state
_db_path = None
_conn = None
_cursor = None
_db_initialized = False

def set_db_path(path):
    """Set the database path for the main database"""
    global _db_path
    _db_path = path

async def init_database_main():
    """Initialize async database connections"""
    global _conn, _cursor, _db_initialized
    
    if _db_initialized or not _db_path:
        return
    
    # Connect to the main database
    _conn = await aiosqlite.connect(_db_path)
    _conn.row_factory = aiosqlite.Row
    _cursor = await _conn.cursor()
    
    _db_initialized = True

    await create_tables()

async def close_database():
    """Close database connections"""
    global _conn, _cursor, _db_initialized
    if _cursor:
        await _cursor.close()
    if _conn:
        await _conn.close()
    _db_initialized = False

async def get_user_global_afk_settings(user_id: int):
    """Get global AFK settings for a user"""
    if not _db_initialized:
        await init_database_main()
    
    async with _cursor.execute(
        "SELECT * FROM afk_global_settings WHERE user_id = ?",
        (user_id,)
    ) as cursor:
        result = await cursor.fetchone()
        return dict(result) if result else None

async def apply_global_settings_to_new_afk_mode(user_id: int, guild_id: int, channel_id: int):
    """Create a new AFK mode with global settings applied"""
    if not _db_initialized:
        await init_database_main()
    
    # Get global settings for this user
    global_settings = await get_user_global_afk_settings(user_id)
    
    # Set defaults
    buy_amount = 0.1
    max_market_cap = None
    liquidity = None
    volume_24h = None
    volume_6h = None
    volume_1h = None
    volume_5m = None
    has_twitter = False
    has_telegram = False
    has_website = False
    profit_threshold = None
    
    # Apply global settings if they exist
    if global_settings:
        buy_amount = global_settings.get('default_buy_amount', 0.1)
        max_market_cap = global_settings.get('default_max_market_cap')
        liquidity = global_settings.get('default_liquidity')
        volume_24h = global_settings.get('default_volume_24h')
        volume_6h = global_settings.get('default_volume_6h')
        volume_1h = global_settings.get('default_volume_1h')
        volume_5m = global_settings.get('default_volume_5m')
        has_twitter = global_settings.get('default_has_twitter', False)
        has_telegram = global_settings.get('default_has_telegram', False)
        has_website = global_settings.get('default_has_website', False)
        profit_threshold = global_settings.get('default_profit_threshold')
    
    # Insert new AFK mode with global settings
    await _cursor.execute(
        """INSERT INTO afk_mode 
           (user_id, guild_id, channel_id, buy_amount, max_market_cap, liquidity, volume_24h, volume_6h, volume_1h, volume_5m, 
            has_twitter, has_telegram, has_website, profit_threshold, is_active, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)""",
        (user_id, guild_id, channel_id, buy_amount, max_market_cap, liquidity, volume_24h, volume_6h, volume_1h, volume_5m,
         has_twitter, has_telegram, has_website, profit_threshold)
    )
    await _conn.commit()
    
    return await _cursor.lastrowid

async def get_db_connection():
    """Get the main database connection"""
    return _conn

async def get_db_cursor():
    """Get the main database cursor"""
    return _cursor

async def execute_query(query, params=None):
    """Execute a database query asynchronously"""
    
    if params:
        await _cursor.execute(query, params)
    else:
        await _cursor.execute(query)
    
    await _conn.commit()
    return _cursor

async def fetch_one(query, params=None):
    """Fetch a single row from database"""
    
    if params:
        await _cursor.execute(query, params)
    else:
        await _cursor.execute(query)
    
    return await _cursor.fetchone()

async def fetch_all(query, params=None):
    """Fetch all rows from database"""
    
    if params:
        await _cursor.execute(query, params)
    else:
        await _cursor.execute(query)
    
    return await _cursor.fetchall()


async def create_tables():
    """Create all necessary database tables asynchronously"""

    # Create users table
    await _cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY,
        first_name TEXT NOT NULL,
        last_name TEXT,
        username TEXT,
        is_bot BOOLEAN,
        is_premium BOOLEAN,
        trial INTEGER DEFAULT 3,
        language_code TEXT,
        pay_public_key TEXT,
        end_subscription TEXT,
        start_date TEXT, 
        is_pay_subscrption BOOLEAN DEFAULT 0,
        referrer_id TEXT DEFAULT NULL,
        referral_reward_wallet TEXT,
        referral_count_no_paid INTEGER DEFAULT 0,
        referral_count_paid INTEGER DEFAULT 0,
        referral_count_paid_week INTEGER DEFAULT 0,
        referral_paided INTEGER DEFAULT 0,
        referral_paided_sol FLOAT DEFAULT 0.0,
        runner_link TEXT DEFAULT NULL,
        runner_updates_link TEXT DEFAULT NULL,
        trading_wallet TEXT DEFAULT NULL,
        unlimited_discord_link TEXT DEFAULT NULL,
        alert_roles TEXT DEFAULT '[]',
        server_roles TEXT DEFAULT '[]',
        last_3day_warning TEXT DEFAULT NULL,
        last_24hour_warning TEXT DEFAULT NULL,
        last_3hour_warning TEXT DEFAULT NULL
    )
    ''')


    # Create swaps table
    await _cursor.execute('''
    CREATE TABLE IF NOT EXISTS swaps (
        user_id INTEGER,
        user_name TEXT,
        token_address TEXT NOT NULL,
        token_symbol TEXT DEFAULT NULL, 
        txn_signature TEXT DEFAULT NULL,
        swap_type TEXT CHECK(swap_type IN ('BUY', 'SELL')) NOT NULL,
        input REAL,
        output REAL,
        balance_sol_before REAL,
        balance_sol_after REAL,
        balance_tokens REAL DEFAULT NULL,
        order_slippage REAL,
        image_url TEXT DEFAULT NULL,
        chat_id INTEGER DEFAULT NULL,
        ref_account TEXT DEFAULT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    ''')



    # Create afk_mode table
    await _cursor.execute('''
    CREATE TABLE IF NOT EXISTS afk_mode (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        guild_id INTEGER NOT NULL,
        channel_id INTEGER NOT NULL,
        -- Basics settings
        buy_amount REAL DEFAULT 0.1,
        min_market_cap REAL DEFAULT NULL,
        max_market_cap REAL DEFAULT NULL,
        slippage REAL DEFAULT NULL,
        tip REAL DEFAULT NULL,
        -- Activity settings
        volume_24h REAL DEFAULT NULL,
        min_transactions INTEGER DEFAULT NULL,
        min_holders INTEGER DEFAULT NULL,
        -- Multiple buys settings
        allow_multiple_buys BOOLEAN DEFAULT 0,
        max_multiple_buys INTEGER DEFAULT 3,
        -- Top holders settings
        max_top1_holder_pct REAL DEFAULT NULL,
        max_top3_holders_pct REAL DEFAULT NULL,
        max_top10_holders_pct REAL DEFAULT NULL,
        max_top30_holders_pct REAL DEFAULT NULL,
        -- SMARTS settings
        min_smartscore REAL DEFAULT NULL,
        min_top_holder_value REAL DEFAULT NULL,
        min_kols INTEGER DEFAULT NULL,
        -- DEV settings
        min_migr_rate REAL DEFAULT NULL,
        allow_dev_bundle BOOLEAN DEFAULT 0,
        require_lifestream BOOLEAN DEFAULT 0,
        min_lifestream_viewers INTEGER DEFAULT NULL,
        -- Social requirements
        has_twitter BOOLEAN DEFAULT 0,
        has_telegram BOOLEAN DEFAULT 0,
        has_website BOOLEAN DEFAULT 0,
        -- Global settings inheritance
        global_set BOOLEAN DEFAULT 1,
        -- Legacy/other settings
        liquidity REAL DEFAULT NULL,
        profit_threshold REAL DEFAULT NULL,
        is_active BOOLEAN DEFAULT 1,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, guild_id, channel_id)
    )
    ''')

    # Create afk_global_settings table
    await _cursor.execute('''
    CREATE TABLE IF NOT EXISTS afk_global_settings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL UNIQUE,
        -- Basics settings
        default_buy_amount REAL DEFAULT 0.1,
        default_min_market_cap REAL DEFAULT NULL,
        default_max_market_cap REAL DEFAULT NULL,
        default_slippage REAL DEFAULT NULL,
        default_tip REAL DEFAULT NULL,
        -- Activity settings
        default_volume_24h REAL DEFAULT NULL,
        default_min_transactions INTEGER DEFAULT NULL,
        default_min_holders INTEGER DEFAULT NULL,
        -- Multiple buys settings
        default_allow_multiple_buys BOOLEAN DEFAULT 0,
        default_max_multiple_buys INTEGER DEFAULT 3,
        -- Top holders settings
        default_max_top1_holder_pct REAL DEFAULT NULL,
        default_max_top3_holders_pct REAL DEFAULT NULL,
        default_max_top10_holders_pct REAL DEFAULT NULL,
        default_max_top30_holders_pct REAL DEFAULT NULL,
        -- SMARTS settings
        default_min_smartscore REAL DEFAULT NULL,
        default_min_top_holder_value REAL DEFAULT NULL,
        default_min_kols INTEGER DEFAULT NULL,
        -- DEV settings
        default_min_migr_rate REAL DEFAULT NULL,
        default_allow_dev_bundle BOOLEAN DEFAULT 0,
        default_require_lifestream BOOLEAN DEFAULT 0,
        default_min_lifestream_viewers INTEGER DEFAULT NULL,
        -- Social requirements
        default_has_twitter BOOLEAN DEFAULT 0,
        default_has_telegram BOOLEAN DEFAULT 0,
        default_has_website BOOLEAN DEFAULT 0,
        -- Legacy/other settings
        default_liquidity REAL DEFAULT NULL,
        default_profit_threshold REAL DEFAULT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # Commit all table creations
    await _conn.commit()
    
    # Initialize default plans
    await initialize_default_plans()
    
    print("✅ All database tables created successfully")

async def insert_swap_db(
    user_id: int,
    user_name: str,
    token_address: str,
    token_symbol: str, 
    swap_type: str,  # 'BUY' or 'SELL'
    input: int,
    output: int,
    balance_sol_before: float,
    balance_sol_after: float,
    order_slippage: float,
    txn_signature: str,
    chat_id: int, 
    ref_account: str):
    try:
        values = (
            user_id,
            user_name,
            token_address,
            token_symbol, 
            txn_signature,
            swap_type,
            input,
            output,
            balance_sol_before,
            balance_sol_after,
            order_slippage,
            chat_id, 
            ref_account
        )

        print("\n📥 Debug: Swap values to insert:")
        print(values)

        await execute_query('''
            INSERT INTO swaps (
                user_id,
                user_name,
                token_address,
                token_symbol,
                txn_signature,
                swap_type,
                input,
                output,
                balance_sol_before,
                balance_sol_after,
                order_slippage,
                chat_id, 
                ref_account           
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', values)
    
        print(f"✅ Swap inserted for user {user_id}")
        return True
    except Exception as e:
        print(f"❌ Error inserting swap: {e}")
        return False
    
 