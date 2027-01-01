"""Proposed tool contracts. Exporting a schema does not register an executable tool."""
import json
from pathlib import Path
from typing import Literal
from pydantic import Field
from shared.strategy import Contract, ID, Portfolio, Window


class Validate(Contract):
    portfolio: Portfolio


class Coverage(Window):
    version_id: ID


class Run(Coverage):
    gap_policy: Literal["skip_session", "reject"]
    same_bar: Literal["stop_first", "target_first", "reject"]
    request_id: ID


class Lookup(Contract):
    run_id: ID


class Trades(Lookup):
    strategy_id: ID | None = None
    cursor: str | None = None
    limit: int = Field(default=100, ge=1, le=500)


class Explain(Lookup):
    event_id: ID


class Compare(Contract):
    run_ids: list[ID] = Field(min_length=2)


class Issue(Contract):
    path: str
    message: str


class Validation(Contract):
    version_id: ID | None
    issues: list[Issue]


class CoverageReport(Contract):
    eligible_days: list[str]
    issues: list[Issue]


class Status(Lookup):
    state: Literal["queued","running","completed","failed","cancelled"]
    issues: list[Issue]


class Summary(Lookup):
    gross_inr: float
    costs_inr: float | None
    net_inr: float | None
    max_drawdown_inr: float
    skipped_days: list[str]


class Trade(Contract):
    strategy_id: ID
    leg_id: ID
    event_id: ID
    timestamp: str
    strike: int
    side: Literal["buy","sell"]
    option: Literal["CE","PE"]
    units: int
    price: float
    reason: str


class Page(Contract):
    trades: list[Trade]
    next_cursor: str | None


class Explanation(Contract):
    reason: str
    source_event_ids: list[ID]


class Comparison(Contract):
    results: list[Summary]


TOOLS = {
    "validate_portfolio": (Validate, Validation, "Validate portfolio and return its immutable version ID."),
    "check_coverage": (Coverage, CoverageReport, "Check requested sessions and data gaps."),
    "run_backtest": (Run, Status, "Queue a historical simulation for a validated portfolio."),
    "get_status": (Lookup, Status, "Read simulation status."),
    "get_summary": (Lookup, Summary, "Read completed simulation metrics."),
    "get_trades": (Trades, Page, "Read a page of simulated fills."),
    "explain_event": (Explain, Explanation, "Trace a simulated decision to recorded events."),
    "compare_runs": (Compare, Comparison, "Compare completed runs."),
}


if __name__ == "__main__":
    docs = Path(__file__).resolve().parents[2] / "docs"
    for name, schema in {
        "portfolio.schema": Portfolio.model_json_schema(),
        "backtest-tools": {k: {"tool": {"type": "function", "function": {
            "name": k, "description": desc, "parameters": req.model_json_schema(mode="validation")}},
            "response": res.model_json_schema(mode="serialization")}
            for k, (req, res, desc) in TOOLS.items()}
    }.items():
        (docs / (name + ".json")).write_text(json.dumps(schema, indent=2), encoding="utf8")
