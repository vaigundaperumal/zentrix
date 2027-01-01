
import json
import time
import html
from pathlib import Path

import streamlit as st

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

SNAPSHOT_PATH = Path("storage/kotak/live_option_chain.json")

st.set_page_config(
    page_title="Kotak Neo | Live Trading Terminal",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# --------------------------------------------------
# CSS DESIGN
# --------------------------------------------------

st.html("""
<style>
.stApp {
    background: #080d18;
    color: #e5e7eb;
}

header[data-testid="stHeader"] {
    background: #080d18;
}

.block-container {
    padding-top: 1.5rem;
    max-width: 1600px;
}

.terminal-header {
    background: linear-gradient(110deg, #14233b, #101827);
    border: 1px solid #263b59;
    border-radius: 14px;
    padding: 22px 25px;
    margin-bottom: 22px;
}

.terminal-title {
    font-size: 27px;
    font-weight: 800;
    color: #f8fafc;
}

.terminal-subtitle {
    color: #94a3b8;
    font-size: 13px;
    margin-top: 6px;
}

.live-status {
    color: #22c55e;
    font-weight: 800;
}

.metric-card {
    background: #111a2b;
    border: 1px solid #26344b;
    border-radius: 12px;
    padding: 15px;
}

.metric-label {
    color: #94a3b8;
    font-size: 12px;
    font-weight: 600;
}

.metric-value {
    color: #f8fafc;
    font-size: 25px;
    font-weight: 800;
    margin-top: 5px;
}

.chain-wrap {
    background: #0e1726;
    border: 1px solid #26344b;
    border-radius: 12px;
    overflow-x: auto;
    width: 100%;
}

.chain-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    font-variant-numeric: tabular-nums;
}

.chain-table th {
    background: #18263b;
    color: #a9bbd2;
    padding: 14px 8px;
    text-align: center;
    border-bottom: 1px solid #34445c;
    font-size: 11px;
    letter-spacing: 0.7px;
    white-space: nowrap;
}

.chain-table td {
    padding: 13px 8px;
    text-align: center;
    border-bottom: 1px solid #1d2a3d;
    color: #dbe5f1;
    white-space: nowrap;
}

.chain-table tbody tr:hover td {
    background: #17253a;
}

.ce-heading {
    color: #22c55e !important;
}

.pe-heading {
    color: #fb7185 !important;
}

.strike-heading {
    color: #facc15 !important;
}

.strike-cell {
    color: #facc15 !important;
    font-weight: 800;
    background: #202b36;
}

.atm-row td {
    background: #332b12 !important;
    border-top: 1px solid #eab308;
    border-bottom: 1px solid #eab308;
}

.atm-row .strike-cell {
    background: #66520b !important;
    color: #fff7cc !important;
}

.price-up {
    color: #4ade80 !important;
    font-weight: 800;
    animation: greenFlash 0.7s ease-out;
}

.price-down {
    color: #fb7185 !important;
    font-weight: 800;
    animation: redFlash 0.7s ease-out;
}

.price-neutral {
    color: #e2e8f0 !important;
    font-weight: 700;
}

@keyframes greenFlash {
    0% {
        background: #14532d;
        box-shadow: inset 0 0 15px #22c55e;
    }
    100% {
        background: transparent;
        box-shadow: none;
    }
}

@keyframes redFlash {
    0% {
        background: #7f1d1d;
        box-shadow: inset 0 0 15px #ef4444;
    }
    100% {
        background: transparent;
        box-shadow: none;
    }
}

.legend {
    color: #94a3b8;
    font-size: 12px;
    padding: 14px 4px;
}

</style>
""")

# --------------------------------------------------
# HEADER
# --------------------------------------------------

st.html("""
<div class="terminal-header">
    <div class="terminal-title">
        ⚡ KOTAK NEO
        <span style="color:#60a5fa">LIVE TERMINAL</span>
    </div>

    <div class="terminal-subtitle">
        CRUDEOIL OPTION CHAIN |
        REAL-TIME MARKET FEED
    </div>
</div>
""")

# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def number(value):
    try:
        if value is None:
            return "—"
        return f"{float(value):,.2f}"
    except (ValueError, TypeError):
        return "—"


def quantity(value):
    try:
        if value is None:
            return "—"
        return f"{int(float(value)):,}"
    except (ValueError, TypeError):
        return "—"


def get_value(contract, key):
    if isinstance(contract, dict):
        return contract.get(key)
    return None


def price_class(contract):
    if not isinstance(contract, dict):
        return "price-neutral"

    current = contract.get("ltp")
    previous = contract.get("previous_ltp")

    try:
        if current is not None and previous is not None:
            if float(current) > float(previous):
                return "price-up"

            if float(current) < float(previous):
                return "price-down"

    except (ValueError, TypeError):
        pass

    return "price-neutral"


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

@st.fragment(run_every=0.7)
def render_dashboard():

    if not SNAPSHOT_PATH.exists():
        st.warning(
            "Waiting for Kotak market feed. "
            "Start the WebSocket in Terminal 1."
        )
        return

    try:
        snapshot = json.loads(
            SNAPSHOT_PATH.read_text(encoding="utf-8")
        )

    except (json.JSONDecodeError, OSError):
        st.info("Receiving market data...")
        return

    # Support both snapshot formats:
    # 1. Dictionary with strikes/ATM
    # 2. Original list of strikes

    if isinstance(snapshot, dict):

        strikes = snapshot.get("strikes", [])
        underlying = snapshot.get("underlying_price")
        atm_strike = snapshot.get("atm_strike")
        contract_count = snapshot.get("contract_count", 0)

    else:

        strikes = snapshot if isinstance(snapshot, list) else []
        underlying = None
        atm_strike = None
        contract_count = len(strikes) * 2

    # --------------------------------------------------
    # FEED STATUS
    # --------------------------------------------------

    try:
        age = time.time() - SNAPSHOT_PATH.stat().st_mtime
    except OSError:
        age = 999

    if age <= 5:
        status = '<span class="live-status">● LIVE</span>'
    else:
        status = '<span style="color:#fbbf24;font-weight:800">● STALE FEED</span>'

    st.html(f"""
    <div style="margin-bottom:18px">
        <b>MARKET STATUS:</b> {status}
        <span style="color:#94a3b8">
            &nbsp; Updated {time.strftime('%H:%M:%S')}
        </span>
    </div>
    """)

    # --------------------------------------------------
    # TOP METRICS
    # --------------------------------------------------

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            "UNDERLYING",
            number(underlying)
        )

    with col2:
        st.metric(
            "ATM STRIKE",
            number(atm_strike)
        )

    with col3:
        st.metric(
            "SUBSCRIBED CONTRACTS",
            contract_count
        )

    st.markdown("### Live Option Chain")

    if not strikes:
        st.info("Waiting for option-chain ticks...")
        return

    # --------------------------------------------------
    # BUILD OPTION CHAIN
    # --------------------------------------------------

    table_rows = []

    for item in strikes:

        ce = item.get("CE")
        pe = item.get("PE")

        strike = item.get("strike")

        is_atm = item.get(
            "is_atm",
            strike == atm_strike
        )

        ce_class = price_class(ce)
        pe_class = price_class(pe)

        row_class = "atm-row" if is_atm else ""

        strike_text = html.escape(
            str(strike if strike is not None else "—")
        )

        atm_marker = " ★" if is_atm else ""

        table_rows.append(f"""
        <tr class="{row_class}">

            <td class="{ce_class}">
                {number(get_value(ce, "ltp"))}
            </td>

            <td>
                {quantity(get_value(ce, "oi"))}
            </td>

            <td>
                {quantity(get_value(ce, "volume"))}
            </td>

            <td class="strike-cell">
                {strike_text}{atm_marker}
            </td>

            <td>
                {quantity(get_value(pe, "volume"))}
            </td>

            <td>
                {quantity(get_value(pe, "oi"))}
            </td>

            <td class="{pe_class}">
                {number(get_value(pe, "ltp"))}
            </td>

        </tr>
        """)

    # --------------------------------------------------
    # FINAL HTML TABLE
    # --------------------------------------------------

    table_html = f"""
    <div class="chain-wrap">

        <table class="chain-table">

            <thead>

                <tr>
                    <th colspan="3" class="ce-heading">
                        CALL OPTIONS (CE)
                    </th>

                    <th class="strike-heading">
                        STRIKE
                    </th>

                    <th colspan="3" class="pe-heading">
                        PUT OPTIONS (PE)
                    </th>
                </tr>

                <tr>
                    <th class="ce-heading">LTP</th>
                    <th>OI</th>
                    <th>VOLUME</th>

                    <th class="strike-heading">PRICE</th>

                    <th>VOLUME</th>
                    <th>OI</th>
                    <th class="pe-heading">LTP</th>
                </tr>

            </thead>

            <tbody>
                {''.join(table_rows)}
            </tbody>

        </table>

    </div>
    """

    st.html(table_html)

    # --------------------------------------------------
    # LEGEND
    # --------------------------------------------------

    st.html("""
    <div class="legend">

        <span style="color:#4ade80">● GREEN</span>
        Price increased

        &nbsp;&nbsp;&nbsp;

        <span style="color:#fb7185">● RED</span>
        Price decreased

        &nbsp;&nbsp;&nbsp;

        <span style="color:#facc15">★ ATM</span>
        At-the-money strike

    </div>
    """)


render_dashboard()
