
import json

from services.stream.adapters.kotak.option_chain import KotakOptionChain

chain = KotakOptionChain()

# Simulate two WebSocket messages
chain.update({
    "trading_symbol": "CRUDEOIL15JAN277350CE",
    "instrument_token": "588691",
    "last_traded_price": 613.0,
    "open_interest": 85,
    "volume_traded_today": 277,
    "buy": [{"price": 612.5, "quantity": 10}],
    "sell": [{"price": 613.5, "quantity": 5}]
})

chain.update({
    "trading_symbol": "CRUDEOIL15JAN277350PE",
    "instrument_token": "588843",
    "last_traded_price": 120.0,
    "open_interest": 200,
    "volume_traded_today": 500,
    "buy": [],
    "sell": []
})

# Simulate another CE price update
chain.update({
    "trading_symbol": "CRUDEOIL15JAN277350CE",
    "instrument_token": "588691",
    "last_traded_price": 615.0,
    "open_interest": 90,
    "volume_traded_today": 280,
    "buy": [],
    "sell": []
})

print("Contract count:", chain.get_contract_count())

print("\nOPTION CHAIN:")
print(json.dumps(chain.snapshot(), indent=4))
