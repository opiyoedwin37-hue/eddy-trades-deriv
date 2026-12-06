import streamlit as st
import pandas as pd
import numpy as np
from collections import Counter

st.set_page_config(page_title="EDDY TRADES | Deriv Analytics", page_icon="📊", layout="wide")

st.title("EDDY TRADES")
st.caption("Deriv Synthetic Indices • Statistical Analysis Dashboard")
st.info("Research tool only. Frequency, streaks and statistical deviations do not predict the next tick or guarantee profitable trades.")

with st.sidebar:
    st.header("Analysis settings")
    digits = st.selectbox("Digit format", [1, 2], index=0,
                          help="Choose the number of final decimal digits to analyse.")
    sample_window = st.selectbox("Rolling sample window", [50, 100, 250, 500, 1000], index=2)
    barrier = st.number_input("Over/Under barrier", min_value=0, max_value=9, value=4)
    match_digit = st.number_input("Matches digit", min_value=0, max_value=9, value=5)

st.subheader("Load tick data")
st.write("Upload a CSV containing a column named `digit` (values 0–9), or a `quote` column from which digits can be extracted.")
uploaded = st.file_uploader("Upload tick-history CSV", type=["csv"])

data = None
if uploaded is not None:
    try:
        df = pd.read_csv(uploaded)
        if "digit" in df.columns:
            d = pd.to_numeric(df["digit"], errors="coerce").dropna().astype(int)
        elif "quote" in df.columns:
            q = pd.to_numeric(df["quote"], errors="coerce").dropna()
            scale = 10 ** digits
            d = ((np.round(q * scale) % 10)).astype(int)
        else:
            st.error("CSV needs a 'digit' or 'quote' column.")
            d = pd.Series(dtype=int)
        d = d[(d >= 0) & (d <= 9)].reset_index(drop=True)
        data = d
    except Exception as e:
        st.error(f"Could not read this CSV: {e}")

if data is None:
    st.markdown("### Quick demonstration")
    st.write("No file uploaded. The dashboard is ready; upload historical tick data to calculate statistics.")
    st.stop()

if len(data) < 10:
    st.warning("Upload at least 10 valid digit observations for a useful summary.")
    st.stop()

n = len(data)
counts = data.value_counts().reindex(range(10), fill_value=0)
freq = counts / n
last = data.tail(sample_window)
last_counts = last.value_counts().reindex(range(10), fill_value=0)
last_freq = last_counts / len(last)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Valid observations", f"{n:,}")
c2.metric("Most frequent digit", str(int(counts.idxmax())))
c3.metric("Least frequent digit", str(int(counts.idxmin())))
c4.metric("Latest digit", str(int(data.iloc[-1])))

st.subheader("Digit distribution")
chart_df = pd.DataFrame({"All observations": freq, f"Last {len(last)}": last_freq})
st.bar_chart(chart_df)
st.caption("The equal-digit reference is 10% per digit under a uniform model. Actual behavior should be assessed from sufficiently large samples.")

st.subheader("Contract outcome frequencies")
even_rate = (data % 2 == 0).mean()
odd_rate = 1 - even_rate
over_rate = (data > barrier).mean()
under_rate = (data < barrier).mean()
equal_barrier = (data == barrier).mean()
matches_rate = (data == match_digit).mean()
differs_rate = 1 - matches_rate

contract_df = pd.DataFrame({
    "Contract outcome": ["Even", "Odd", f"Over {barrier}", f"Under {barrier}", f"Equal to {barrier} (neither)", f"Matches {match_digit}", f"Differs {match_digit}"],
    "Observed rate": [even_rate, odd_rate, over_rate, under_rate, equal_barrier, matches_rate, differs_rate],
})
contract_df["Observed rate"] = contract_df["Observed rate"].map(lambda x: f"{x:.2%}")
st.dataframe(contract_df, use_container_width=True, hide_index=True)

st.subheader("Streak analysis")
def longest_run(values):
    best = current = 0
    previous = None
    for value in values:
        if value == previous:
            current += 1
        else:
            current = 1
            previous = value
        best = max(best, current)
    return best

parity = (data % 2).map({0: "Even", 1: "Odd"}).tolist()
over_under = ["Over" if x > barrier else "Under" if x < barrier else "Equal" for x in data]
a, b, c = st.columns(3)
a.metric("Longest identical-digit run", longest_run(data.tolist()))
b.metric("Longest parity run", longest_run(parity))
c.metric("Longest Over/Under run", longest_run(over_under))

st.subheader("Uniform-baseline chi-square check")
expected = n / 10
chi2 = float((((counts - expected) ** 2) / expected).sum())
st.metric("Chi-square statistic (9 df)", f"{chi2:.3f}")
st.caption("This is a descriptive screening statistic, not proof of predictability. Serial dependence, changing distributions, sample selection and multiple testing can invalidate simple interpretations.")

out = pd.DataFrame({"digit": data})
st.download_button("Download cleaned digit data", out.to_csv(index=False), "eddy_trades_clean_digits.csv", "text/csv")
st.success("Analysis complete.")
