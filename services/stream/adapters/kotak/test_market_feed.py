
import asyncio
import json
from pathlib import Path

from services.stream.adapters.kotak.client import KotakClient
from services.stream.adapters.kotak.market_feed import KotakMarketFeed


SNAPSHOT_PATH = Path("storage/kotak/live_option_chain.json")


async def main():
    kotak = KotakClient()
    client = kotak.authenticate()

    feed = KotakMarketFeed(client)

    SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)

    print("\nStarting Kotak market feed...\n")

    async for update in feed.stream():

        snapshot = feed.get_option_chain()

        SNAPSHOT_PATH.write_text(
            json.dumps(snapshot, indent=2, default=str),
            encoding="utf-8"
        )

        print(
            f"{update['symbol']} | "
            f"LTP: {update['ltp']} | "
            f"OI: {update['oi']} | "
            f"Volume: {update['volume']}"
        )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nMarket feed stopped.")
    except Exception as error:
        print("\nMarket feed error:", error)
        raise
