from pathlib import Path

import duckdb


# --------------------------------------------------
# SECTION 1: DATABASE PATH
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATABASE_DIR = PROJECT_ROOT / "storage" / "database"
DATABASE_PATH = DATABASE_DIR / "nifty_market.duckdb"

DATABASE_DIR.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# SECTION 2: SUPPORTED DTE TABLES
# --------------------------------------------------

DTE_TABLES = {
    0: "nifty_dte_0",
    1: "nifty_dte_1",
    2: "nifty_dte_2",
    3: "nifty_dte_3",
    4: "nifty_dte_4",
}


# --------------------------------------------------
# SECTION 3: MARKET DATA TABLE SCHEMA
# --------------------------------------------------

MARKET_TABLE_SCHEMA = """
    trading_date DATE NOT NULL,
    timestamp TIMESTAMP NOT NULL,

    spot JSON NOT NULL,

    options_ce JSON NOT NULL,
    options_pe JSON NOT NULL,

    premium_call JSON NOT NULL,
    premium_put JSON NOT NULL,

    PRIMARY KEY (trading_date, timestamp)
"""


# --------------------------------------------------
# SECTION 4: INGESTION BATCH TRACKING
# --------------------------------------------------

INGESTION_SCHEMA = """
    batch_id VARCHAR PRIMARY KEY,
    index_name VARCHAR NOT NULL,
    dte SMALLINT NOT NULL,

    started_at TIMESTAMP NOT NULL,
    completed_at TIMESTAMP,

    contracts_processed INTEGER DEFAULT 0,
    candles_inserted BIGINT DEFAULT 0,
    failed_files INTEGER DEFAULT 0,

    status VARCHAR NOT NULL
"""


# --------------------------------------------------
# SECTION 5: CREATE TABLES
# --------------------------------------------------

def create_database():

    connection = duckdb.connect(str(DATABASE_PATH))

    try:

        print("Creating NIFTY DTE tables...")

        for dte, table_name in DTE_TABLES.items():

            connection.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {table_name} (
                    {MARKET_TABLE_SCHEMA}
                )
                """
            )

            print(f"Created: {table_name}")

        connection.execute(
            f"""
            CREATE TABLE IF NOT EXISTS ingestion_batches (
                {INGESTION_SCHEMA}
            )
            """
        )

        print("Created: ingestion_batches")

        print("\nDatabase schema created successfully.")
        print(f"Database: {DATABASE_PATH}")

    finally:
        connection.close()


# --------------------------------------------------
# SECTION 6: ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":
    create_database()
