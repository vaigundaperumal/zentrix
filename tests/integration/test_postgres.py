from pathlib import Path

import os
import psycopg
from dotenv import load_dotenv

# Load environment variables from the root .env file
load_dotenv(dotenv_path=Path(__file__).resolve().parents[2] / ".env")

# Read the PostgreSQL connection URL
database_url = os.getenv("DATABASE_URL")

# Connect to PostgreSQL
with psycopg.connect(database_url) as connection:

    # Create a cursor to execute SQL queries
    with connection.cursor() as cursor:

        # Execute a simple SQL query
        cursor.execute("SELECT version();")

        # Fetch the query result
        result = cursor.fetchone()

        print("PostgreSQL connected successfully!")
        print(result[0])

