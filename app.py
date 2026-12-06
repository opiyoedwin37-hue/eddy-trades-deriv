
import json
import time
from decimal import Decimal, InvalidOperation

import pandas as pd
import streamlit as st
import websocket

WS_URL = "wss://api.derivws.com/trading/v1/options/ws/public"

st.set_page_config(page_title="EDDY TRADES | Live Deriv Analytics", page_icon="📊", layout="wide")
st.title("EDDY TRADES")
st.caption("Deriv Synthetic Indices • Live Read-only Analytics")
st.info(
    "Research tool only. Frequencies and streaks do not predict the next tick. "
    "This version reads public market data only and cannot trade."
)

st.sidebar.header("Analysis settings")
barrier = st.sidebar.slider("Over/Under barrier", 0, 9, 4)
match_digit = st.sidebar.slider("Matches/Differs digit", 0, 9, 5)
capture_seconds = st.sidebar.select_slider(
    "Live capture duration", options=[5, 10, 15, 20, 30], value=15
)


def request_once(payload, expected_type, timeout=8):
    ws = websocket.create_connection(WS_URL, timeout=timeout)
    try:
        ws.send(json.dumps(payload))
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                message = json.loads(ws.recv())
            except websocket.WebSocketTimeoutException:
                continue
            if message.get("error"):
                raise RuntimeError(message["error"].get("message", "Deriv API error"))
            if message.get("msg_type") == expected_type:
                return message
        raise TimeoutError(f"Timed out waiting for {expected_type}.")
    finally:
        ws.close()


def load_markets():
    response = request_once(
        {"active_symbols": "brief", "req_id": 1}, "active_symbols"
    )
    markets = []
    for item in response.get("active_symbols", []):
        display = item.get("display_name", "")
        symbol = item.get("symbol", "")
        market = item.get("market", "")
        submarket = item.get("submarket", "")
        if (
            "volatility" in display.lower()
            or "synthetic" in market.lower()
            or "synthetic" in submarket.lower()
        ):
            markets.append({
                "label": f"{display} ({symbol})",
                "symbol": symbol,
            })
    return markets


def digit_from_quote(quote, pip_size):
    try:
        places = int(pip_size)
        value = Decimal(str(quote))
        formatted = f"{value:.{places}f}"
        return int(formatted[-1])
    except (ValueError, InvalidOperation, TypeError, IndexError):
        return None


def capture_ticks(symbol, seconds):
    ws = websocket.create_connection(WS_URL, timeout=5)
    rows = []
    try:
        ws.send(json.dumps({"ticks": symbol, "subscribe": 1, "req_id": 2}))
        deadline = time.time() + seconds
        ws.settimeout(2)
        while time.time() < deadline:
            try:
                message = json.loads(ws.recv())
            except websocket.WebSocketTimeoutException:
                continue
            if message.get("error"):
                raise RuntimeError(message["error"].get("message", "Deriv API error"))
            tick = message.get("tick")
            if message.get("msg_type") == "tick" and tick:
                digit = digit_from_quote(tick.get("quote"), tick.get("pip_size"))
                if digit is not None:
                    rows.append({
                        "time_utc": tick.get("epoch"),
                        "symbol": tick.get("symbol", symbol),
                        "quote": tick.get("quote"),
                        "pip_size": tick.get("pip_size"),
                        "digit": digit,
                    })
    finally:
        try:
            ws.send(json.dumps({"forget_all": "ticks"}))
        except Exception:
            pass
        ws.close()
    return rows


def longest_run(values):
    best = current = 0
    previous = object()
    for value in values:
        if value == previous:
            current += 1
        else:
            current, previous = 1, value
        best = max(best, current)
    return best


if "markets" not in st.session_state:
    st.session_state.markets = []
if "live_rows" not in st.session_state:
    st.session_state.live_rows = []
if "live_symbol" not in st.session_state:
    st.session_state.live_symbol = None

if st.button("Load available Deriv markets", use_container_width=True):
    try:
        with st.spinner("Connecting to Deriv public market data..."):
            st.session_state.markets = load_markets()
        st.success(f"Loaded {len(st.session_state.markets)} markets.")
    except Exception as exc:
        st.error(f"Could not load markets: {exc}")

if st.session_state.markets:
    labels = [m["label"] for m in st.session_state.markets]
    selected_label = st.selectbox("Choose a Volatility Index", labels)
    selected = next(m for m in st.session_state.markets if m["label"] == selected_label)
    st.write(f"Selected symbol: **{selected['symbol']}**")

    if st.button(
        f"Collect {capture_seconds} seconds of live ticks",
        type="primary",
        use_container_width=True,
    ):
        try:
            with st.spinner("Receiving live ticks..."):
                st.session_state.live_rows = capture_ticks(
                    selected["symbol"], capture_seconds
                )
                st.session_state.live_symbol = selected["symbol"]
            if st.session_state.live_rows:
                st.success(f"Received {len(st.session_state.live_rows)} ticks.")
            else:
                st.warning("No usable ticks arrived. Try again.")
        except Exception as exc:
            st.error(f"Live data connection failed: {exc}")

if st.session_state.live_rows:
    df = pd.DataFrame(st.session_state.live_rows)
    data = df["digit"].astype(int)
    n = len(data)
    counts = data.value_counts().reindex(range(10), fill_value=0)

    st.subheader(f"Live analysis — {st.session_state.live_symbol}")
    a, b, c, d = st.columns(4)
    a.metric("Ticks received", f"{n:,}")
    b.metric("Most frequent digit", str(int(counts.idxmax())))
    c.metric("Least frequent digit", str(int(counts.idxmin())))
    d.metric("Latest digit", str(int(data.iloc[-1])))

    st.subheader("Digit distribution")
    st.bar_chart(pd.DataFrame({"Count": counts}))

    even = (data % 2 == 0).mean()
    over = (data > barrier).mean()
    under = (data < barrier).mean()
    equal = (data == barrier).mean()
    matches = (data == match_digit).mean()

    outcomes = pd.DataFrame({
        "Contract outcome": [
            "Even", "Odd", f"Over {barrier}", f"Under {barrier}",
            f"Equal to {barrier}", f"Matches {match_digit}", f"Differs {match_digit}"
        ],
        "Observed rate": [
            even, 1 - even, over, under, equal, matches, 1 - matches
        ],
    })
    outcomes["Observed rate"] = outcomes["Observed rate"].map(
        lambda value: f"{value:.2%}"
    )
    st.subheader("Observed contract outcome frequencies")
    st.dataframe(outcomes, use_container_width=True, hide_index=True)

    parity = ["Even" if x % 2 == 0 else "Odd" for x in data]
    over_under = [
        "Over" if x > barrier else "Under" if x < barrier else "Equal"
        for x in data
    ]
    x, y, z = st.columns(3)
    x.metric("Longest identical-digit run", longest_run(data.tolist()))
    y.metric("Longest parity run", longest_run(parity))
    z.metric("Longest Over/Under run", longest_run(over_under))

    st.subheader("Captured tick records")
    st.dataframe(df.tail(100), use_container_width=True, hide_index=True)
    st.download_button(
        "Download captured live ticks",
        df.to_csv(index=False),
        file_name=f"eddy_trades_{st.session_state.live_symbol}_ticks.csv",
        mime="text/csv",
    )
else:
    st.info("Load available markets above, choose a symbol, then collect live ticks.")

st.caption(
    "No login, password, API token, or trade permission is used. "
    "Digit statistics are descriptive, not a reliable trading signal."
)
