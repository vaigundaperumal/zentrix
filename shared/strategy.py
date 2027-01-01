"""Draft shared contracts for historical NIFTY strategies. No execution or broker calls."""
from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Clock = Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
ID = Annotated[str, Field(min_length=1, max_length=100)]
Positive = Annotated[float, Field(gt=0)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Risk(Contract):
    unit: Literal["premium_points", "premium_pct", "underlying_points", "underlying_pct"]
    value: Positive


class Momentum(Risk):
    direction: Literal["up", "down"]


class Breakout(Contract):
    until: Clock
    source: Literal["option", "underlying"]
    edge: Literal["high", "low"]


class Trail(Contract):
    unit: Literal["premium_points", "premium_pct"]
    every: Positive
    move_stop: Positive


class Offset(Contract):
    method: Literal["strike_offset"]
    steps: int = Field(description="0 ATM, positive OTM, negative ITM for either option side")
    reference: Literal["spot", "synthetic"] = "spot"


class Premium(Contract):
    method: Literal["closest", "at_least", "at_most"]
    value: Positive


class Band(Contract):
    method: Literal["premium_range"]
    low: Positive
    high: Positive
    pick: Literal["lowest", "highest"]

    @model_validator(mode="after")
    def ordered(self):
        if self.low > self.high:
            raise ValueError("Reversed premium band")
        return self


class Width(Contract):
    method: Literal["straddle_width", "atm_pct"]
    signed_factor: float


class Retry(Contract):
    mode: Literal["at_cost", "asap", "repeat_entry"]
    reverse: bool = False
    count: int = Field(ge=1, le=10)
    wait_minutes: int = Field(default=0, ge=0)


class Activate(Contract):
    mode: Literal["activate"]
    leg_ids: list[ID] = Field(min_length=1, max_length=10)
    wait_minutes: int = Field(default=0, ge=0)


Action = Annotated[Retry | Activate, Field(discriminator="mode")]


class Leg(Contract):
    id: ID
    side: Literal["buy", "sell"]
    option: Literal["CE", "PE"]
    lots: int = Field(ge=1)
    expiry: Literal["weekly"] = "weekly"
    strike: Annotated[Offset | Premium | Band | Width, Field(discriminator="method")]
    momentum: Momentum | None = None
    breakout: Breakout | None = None
    stop: Risk | None = None
    target: Risk | None = None
    trail: Trail | None = None
    on_stop: Action | None = None
    on_target: Action | None = None

    @model_validator(mode="after")
    def triggers(self):
        if (self.on_stop or self.trail) and not self.stop:
            raise ValueError("Stop action or trail needs a stop")
        if self.on_target and not self.target:
            raise ValueError("Target action needs a target")
        return self


class Limit(Contract):
    unit: Literal["inr", "premium_pct"]
    value: Positive


class Lock(Contract):
    trigger_inr: Positive
    lock_inr: float


class BasketTrail(Contract):
    every_inr: Positive
    move_stop_inr: Positive


class Basket(Contract):
    stop: Limit | None = None
    target: Limit | None = None
    momentum: Momentum | None = None
    on_stop: Retry | None = None
    on_target: Retry | None = None
    profit_lock: Lock | None = None
    trail: BasketTrail | None = None


class Strategy(Contract):
    id: ID
    entry: Clock
    exit: Clock
    cancel_at: Clock | None = None
    positive_set: ID | None = None
    no_reentry_after: Clock | None = None
    stop_monitoring_after: Clock | None = None
    square_off: Literal["partial", "complete"] = "partial"
    breakeven: Literal["off", "all", "stop_legs"] = "off"
    legs: list[Leg] = Field(min_length=1, max_length=10)
    lazy: list[Leg] = Field(default_factory=list, max_length=20)
    basket: Basket = Field(default_factory=Basket)

    @model_validator(mode="after")
    def validate_graph(self):
        if not "09:15" <= self.entry < self.exit <= "15:30":
            raise ValueError("Invalid session times")
        if self.cancel_at and not self.entry < self.cancel_at <= self.exit:
            raise ValueError("Initial entry cutoff must follow entry and be no later than exit")
        for cutoff in (self.no_reentry_after, self.stop_monitoring_after):
            if cutoff and not self.entry <= cutoff <= self.exit:
                raise ValueError("Cutoff outside strategy window")
        if (self.basket.on_stop and not self.basket.stop) or (self.basket.on_target and not self.basket.target):
            raise ValueError("Basket re-entry needs a matching trigger")
        legs = self.legs + self.lazy
        if len({l.id for l in legs}) != len(legs):
            raise ValueError("Duplicate leg ID")
        if any(sum(l.option == side for l in self.lazy) > 10 for side in ("CE", "PE")):
            raise ValueError("Maximum 10 lazy legs per side")
        lazy = {l.id: l for l in self.lazy}
        seen = set()

        def visit(leg, path):
            if leg.id in path:
                raise ValueError("Cyclic lazy leg activation")
            if leg.id in seen:
                return
            if leg.breakout and not self.entry < leg.breakout.until < self.exit:
                raise ValueError("Invalid breakout end")
            for action in (leg.on_stop, leg.on_target):
                if isinstance(action, Activate):
                    if len(set(action.leg_ids)) != len(action.leg_ids):
                        raise ValueError("Duplicate activation")
                    for ref in action.leg_ids:
                        if ref not in lazy:
                            raise ValueError(f"Unknown lazy leg {ref}")
                        visit(lazy[ref], path | {leg.id})
            seen.add(leg.id)

        for leg in self.legs:
            visit(leg, set())
        if len(seen) != len(legs):
            raise ValueError("Unreachable lazy leg")
        return self


class Item(Contract):
    strategy_id: ID
    enabled: bool = True
    multiplier: int = Field(default=1, ge=1)
    weekdays: list[Literal["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]] | None = Field(default=None, min_length=1)


class Portfolio(Contract):
    version: Literal["1.0"]
    underlying: Literal["NIFTY"]
    dte: Literal[0]
    stop_inr: Positive | None = None
    strategies: list[Strategy] = Field(min_length=1)
    items: list[Item] = Field(min_length=1)

    @model_validator(mode="after")
    def references(self):
        ids = {s.id for s in self.strategies}
        if len(ids) != len(self.strategies) or any(i.strategy_id not in ids for i in self.items):
            raise ValueError("Duplicate strategy or missing reference")
        return self


class Window(Contract):
    start: date
    end: date

    @model_validator(mode="after")
    def dates(self):
        if self.end < self.start:
            raise ValueError("Reversed dates")
        return self
