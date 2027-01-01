
import re
from datetime import datetime, timezone


class KotakOptionChain:

    def __init__(self):
        self.contracts = {}
        self.underlying_price = None
        self.atm_strike = None

    # ---------------------------------------------
    # Convert SDK message to dictionary
    # ---------------------------------------------

    @staticmethod
    def _to_dict(message):

        if isinstance(message, dict):
            return message

        if hasattr(message, "model_dump"):
            return message.model_dump()

        if hasattr(message, "dict"):
            return message.dict()

        return vars(message)

    # ---------------------------------------------
    # Identify strike and option type
    # ---------------------------------------------

    @staticmethod
    def _identify_contract(symbol):

        match = re.search(r"(\d{4,6})(CE|PE)$", symbol)

        if not match:
            return None, None

        strike = float(match.group(1)[2:])
        option_type = match.group(2)

        return strike, option_type

    # ---------------------------------------------
    # Register subscribed contracts
    # ---------------------------------------------

    def register_contracts(self, contracts):

        for item in contracts:

            symbol = item.get("trading_symbol")

            if not symbol:
                continue

            strike, option_type = self._identify_contract(symbol)

            if strike is None:
                continue

            key = (strike, option_type)

            self.contracts[key] = {
                "strike": strike,
                "option_type": option_type,
                "symbol": symbol,
                "token": item.get("instrument_token"),
                "exchange_segment": item.get("exchange_segment"),
                "ltp": None,
                "previous_ltp": None,
                "open": None,
                "high": None,
                "low": None,
                "close": None,
                "oi": None,
                "volume": None,
                "average_trade_price": None,
                "net_change": None,
                "net_change_percent": None,
                "buy_quantity": None,
                "sell_quantity": None,
                "bid": [],
                "ask": [],
                "last_trade_time": None,
                "last_update_time": None,
                "price_direction": "neutral",
                "received_at": None
            }

    # ---------------------------------------------
    # Price direction
    # ---------------------------------------------

    @staticmethod
    def _get_direction(previous, current):

        if previous is None or current is None:
            return "neutral"

        if current > previous:
            return "up"

        if current < previous:
            return "down"

        return "neutral"

    # ---------------------------------------------
    # Update live market data
    # ---------------------------------------------

    def update(self, message):

        data = self._to_dict(message)

        symbol = data.get("trading_symbol")

        if not symbol:
            return None

        strike, option_type = self._identify_contract(symbol)

        if strike is None:
            return None

        key = (strike, option_type)

        if key not in self.contracts:
            self.register_contracts([data])

        contract = self.contracts[key]

        previous_ltp = contract["ltp"]
        current_ltp = data.get("last_traded_price")

        contract.update({

            "previous_ltp": previous_ltp,
            "ltp": current_ltp,

            "token": data.get(
                "instrument_token", contract["token"]
            ),

            "exchange_segment": data.get(
                "exchange_segment", contract["exchange_segment"]
            ),

            "open": data.get("open_price"),
            "high": data.get("high_price"),
            "low": data.get("low_price"),
            "close": data.get("close_price"),

            "oi": data.get("open_interest"),
            "volume": data.get("volume_traded_today"),

            "average_trade_price": data.get("average_trade_price"),
            "net_change": data.get("net_change"),
            "net_change_percent": data.get("net_change_percent"),

            "buy_quantity": data.get("total_buy_quantity"),
            "sell_quantity": data.get("total_sell_quantity"),

            "bid": data.get("buy", []),
            "ask": data.get("sell", []),

            "last_trade_time": data.get("last_trade_time"),
            "last_update_time": data.get("last_update_time"),

            "price_direction": self._get_direction(
                previous_ltp, current_ltp
            ),

            "received_at": datetime.now(timezone.utc).isoformat()
        })

        return contract

    # ---------------------------------------------
    # Underlying price
    # ---------------------------------------------

    def update_underlying(self, price):

        self.underlying_price = float(price)

        strikes = sorted({
            strike for strike, option_type in self.contracts
        })

        if strikes:
            self.atm_strike = min(
                strikes,
                key=lambda strike: abs(
                    strike - self.underlying_price
                )
            )

    # ---------------------------------------------
    # Full option chain snapshot
    # ---------------------------------------------

    def snapshot(self):

        strikes = sorted({
            strike for strike, option_type in self.contracts
        })

        result = []

        for strike in strikes:

            result.append({
                "strike": strike,
                "is_atm": strike == self.atm_strike,
                "CE": self.contracts.get((strike, "CE")),
                "PE": self.contracts.get((strike, "PE"))
            })

        return {
            "underlying_price": self.underlying_price,
            "atm_strike": self.atm_strike,
            "contract_count": len(self.contracts),
            "strikes": result
        }

    # ---------------------------------------------
    # Contract count
    # ---------------------------------------------

    def get_contract_count(self):

        return len(self.contracts)
