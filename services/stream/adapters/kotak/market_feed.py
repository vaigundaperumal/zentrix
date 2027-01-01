
import json

from pathlib import Path

from neo_api_client.websocket.feed import WsToken

from services.stream.adapters.kotak.option_chain import KotakOptionChain


class KotakMarketFeed:

    def __init__(self, client):

        self.client = client
        self.chain = KotakOptionChain()

        self.subscription_path = (
            Path("storage/kotak/crudeoil_subscription.json")
        )

        self.tokens = []

    # ---------------------------------------------
    # Load subscription contracts
    # ---------------------------------------------

    def load_contracts(self):

        with open(
            self.subscription_path,
            "r",
            encoding="utf-8"
        ) as file:

            contracts = json.load(file)

        self.tokens = [
            WsToken(
                exchange_segment=item["exchange_segment"],
                instrument_token=item["instrument_token"]
            )
            for item in contracts
        ]

        print("Contracts loaded:", len(self.tokens))
        self.chain.register_contracts(contracts)

    # ---------------------------------------------
    # Live WebSocket stream
    # ---------------------------------------------

    async def stream(self):

        if not self.tokens:
            self.load_contracts()

        print("Connecting to Kotak SFeed...")

        async with self.client.create_websocket() as ws:

            print("WebSocket connected.")

            await ws.subscribe_scrips(self.tokens)

            print(
                "Subscription request sent:",
                len(self.tokens)
            )

            print("Receiving live market data...")

            async for message in ws:

                updated = self.chain.update(message)

                if updated is not None:
                    yield updated

    # ---------------------------------------------
    # Get current option chain
    # ---------------------------------------------

    def get_option_chain(self):

        return self.chain.snapshot()

    # ---------------------------------------------
    # Get subscribed contract count
    # ---------------------------------------------

    def get_contract_count(self):

        return self.chain.get_contract_count()
