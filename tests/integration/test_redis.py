from pathlib import Path
import os
import redis
from dotenv import load_dotenv

# Load environment variables
load_dotenv(dotenv_path=Path(__file__).resolve().parents[2] / ".env")

# Connect to Redis using the URL from .env
redis_url = os.getenv("REDIS_URL")
client = redis.from_url(redis_url, decode_responses=True)

# Check whether Redis is responding
print("Redis connection:", client.ping())

# Store a temporary test value
client.set("project_status", "NIFTY platform is running")

# Retrieve the stored value
value = client.get("project_status")

print("Stored value:", value)

# Remove the test key
client.delete("project_status")

print("Redis test completed!")

