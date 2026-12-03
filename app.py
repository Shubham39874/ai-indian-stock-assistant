import os
import re
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from database.database import (
    init_db,
    save_recommendation,
    get_recent_recommendations,
    upsert_portfolio_item,
    delete_portfolio_item,
    get_portfolio_items,
)
from utils.config import get_gemini_api_key, LIQUID_UNIVERSE, SYMBOL_ALIASES, get_dynamic_universe
from services.market_data import resolve_ticker, fetch_price_history, fetch_macro_context
from services.technical_analysis import compute_technicals
from services.financial_data import fetch_raw_financials
from services.fundamentals import parse_fundamentals_and_valuation
from services.news_service import fetch_stock_news, fetch_indian_macro_news
from services.scoring_engine import score_candidate
from services.portfolio_service import evaluate_portfolio
from services.gemini_service import generate_research_analysis

# Initialize SQLite database
init_db()

st.set_page_config(
    page_title="AI Indian Stock Research Assistant",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------- HELPER FUNCTIONS ---------------- #

def detect_intent_and_tickers(query: str):
    """Identifies whether the query is a market-wide scan, portfolio review, or specific stock query."""
    q_upper = query.upper()
    q_lower = query.lower()

    is_scan = any(
        phrase in q_lower
        for phrase in [
            "which stock should i buy",
            "best stocks",
            "give me 5 stocks",
            "top stocks",
            "what to buy today",
            "next 1-3 months",
        ]
    )
    is_portfolio_query = "portfolio" in q_lower or "my holdings" in q_lower

    found_symbols = []
    # 1. Check known aliases
    for alias, sym in SYMBOL_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", q_upper):
            if sym not in found_symbols:
                found_symbols.append(sym)

    # 2. Check universe symbols
    for item in LIQUID_UNIVERSE:
        base = item["symbol"].replace(".NS", "")
        if re.search(rf"\b{re.escape(base)}\b", q_upper):
            if item["symbol"] not in found_symbols:
                found_symbols.append(item["symbol"])

    # 3. Check explicit .NS or .BO tickers in text
    explicit = re.findall(r"\b[A-Z0-9&]{2,15}\.(?:NS|BO)\b", q_upper)
    for sym in explicit:
        if sym not in found_symbols:
            found_symbols.append(sym)

    return is_scan, is_portfolio_query, found_symbols

def analyze_single_stock(symbol: str, macro: dict, custom_note: str = None) -> dict:
    """Runs full data collection + technicals + fundamentals + news + scoring for one stock."""
    df_hist = fetch_price_history(symbol, period="1y")
    tech = compute_technicals(df_hist)
    raw_fin = fetch_raw_financials(symbol)
    fund = parse_fundamentals_and_valuation(raw_fin)
    comp_name = fund.get("name") if fund.get("available") else symbol.replace(".NS", "")
    news = fetch_stock_news(symbol, comp_name, limit=6)
    score_data = score_candidate(symbol, fund, tech, news, macro)

    return {
        "symbol": symbol,
        "company_name": comp_name,
        "special_note": custom_note,
        "history_df": df_hist,
        "technicals": tech,
        "fundamentals": fund,
        "news": news,
        "scoring": score_data,
    }

def screen_liquid_universe(macro: dict, exclude_symbols: list = None, top_n: int = 3) -> list:
    """Screens a rotating cross-sector sample of liquid NSE stocks and returns only the top picks."""
    candidates = get_dynamic_universe(sample_size=12, exclude_symbols=exclude_symbols)
    results = []
    progress = st.progress(0, text="Screening diversified NSE sectors...")
    total = len(candidates)

    for idx, item in enumerate(candidates):
        sym = item["symbol"]
        progress.progress((idx + 1) / total, text=f"Analyzing {item['name']} ({item['sector']})...")
        analysis = analyze_single_stock(sym, macro)
        results.append(analysis)

    progress.empty()
    results.sort(key=lambda x: x["scoring"]["total_score"], reverse=True)
    return results[:top_n]

def plot_stock_charts(df: pd.DataFrame, title: str, chart_key: str):
    """Creates Plotly Candlestick with 20/50/200 DMA and separate Volume chart."""
    if df is None or df.empty:
        st.info("Price chart unavailable due to missing historical data.")
        return

    df_plot = df.tail(180).copy()
    df_plot["DMA20"] = df["Close"].rolling(20).mean().tail(180)
    df_plot["DMA50"] = df["Close"].rolling(50).mean().tail(180)
    df_plot["DMA200"] = df["Close"].rolling(200).mean().tail(180)

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.06,
        row_heights=[0.72, 0.28],
        subplot_titles=(f"{title} — Price & Moving Averages", "Daily Volume"),
    )

    fig.add_trace(
        go.Candlestick(
            x=df_plot.index,
            open=df_plot["Open"],
            high=df_plot["High"],
            low=df_plot["Low"],
            close=df_plot["Close"],
            name="Price",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(go.Scatter(x=df_plot.index, y=df_plot["DMA20"], name="20 DMA", line=dict(width=1.3, color="#2962FF")), row=1, col=1)
    fig.add_trace(go.Scatter(x=df_plot.index, y=df_plot["DMA50"], name="50 DMA", line=dict(width=1.5, color="#FF6D00")), row=1, col=1)
    fig.add_trace(go.Scatter(x=df_plot.index, y=df_plot["DMA200"], name="200 DMA", line=dict(width=1.8, color="#AA00FF")), row=1, col=1)

    colors = ["#26a69a" if c >= o else "#ef5350" for c, o in zip(df_plot["Close"], df_plot["Open"])]
    fig.add_trace(
        go.Bar(x=df_plot.index, y=df_plot["Volume"], name="Volume", marker_color=colors),
        row=2,
        col=1,
    )

    fig.update_layout(
        height=560,
        xaxis_rangeslider_visible=False,
        margin=dict(l=10, r=10, t=40, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    st.plotly_chart(fig, use_container_width=True, key=chart_key)

def render_stock_drilldown(stock_bundle: dict, unique_prefix: str = "chart"):
    """Renders compact cards and keeps the chart tucked inside an expander for the suggested stock."""
    tech = stock_bundle["technicals"]
    fund = stock_bundle["fundamentals"]
    score = stock_bundle["scoring"]
    news = stock_bundle["news"]
    rr = score["risk_reward"]

    st.subheader(f"📊 {stock_bundle['company_name']} ({stock_bundle['symbol']})")
    if stock_bundle.get("special_note"):
        st.info(stock_bundle["special_note"])

    # Metric Cards
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Current Price", f"₹{tech.get('cmp', 'N/A')}", f"{tech.get('day_change_pct', 0)}%")
    c2.metric("Research Score", f"{score['total_score']} / 100", score["tier"])
    c3.metric("52W High / Low", f"₹{tech.get('high_52w', 'N/A')}", f"Low: ₹{tech.get('low_52w', 'N/A')}")
    c4.metric("RSI (14) & Trend", f"{tech.get('rsi_14', 'N/A')}", tech.get("trend", "N/A"))
    c5.metric("R:R (Target 1)", f"{rr.get('rr_1', 'N/A')}x", f"SL: ₹{rr.get('stop_loss', 'N/A')}")

    # Chart is collapsed by default so it only opens when you want to inspect the suggested stock
    with st.expander("📉 Price & Volume Chart", expanded=False):
        plot_stock_charts(
            stock_bundle["history_df"],
            stock_bundle["symbol"],
            chart_key=f"{unique_prefix}_{stock_bundle['symbol']}"
        )

    with st.expander("🏢 Fundamentals & Valuation", expanded=False):
        if fund.get("available"):
            if fund.get("banking_note"):
                st.warning(fund["banking_note"])
            fcol1, fcol2 = st.columns(2)
            with fcol1:
                st.json({
                    "Sector": fund.get("sector"),
                    "Market Cap (₹ Cr)": fund.get("market_cap_cr"),
                    "Revenue YoY (%)": fund.get("revenue_yoy_pct"),
                    "PAT YoY (%)": fund.get("pat_yoy_pct"),
                    "ROE (%)": fund.get("roe_pct"),
                    "Debt / Equity": fund.get("debt_to_equity"),
                })
            with fcol2:
                st.json({
                    "Trailing P/E": fund.get("pe_trailing"),
                    "Forward P/E": fund.get("pe_forward"),
                    "Price / Book": fund.get("pb_ratio"),
                    "EV / EBITDA": fund.get("ev_to_ebitda"),
                })

    with st.expander("📰 Latest News & Risks", expanded=False):
        if news:
            for item in news[:5]:
                st.markdown(f"- **[{item['classification']}]** [{item['headline']}]({item['url']}) — *{item['source']}*")
        if score["missing_data_notes"]:
            st.caption("⚠️ Data caveats: " + "; ".join(score["missing_data_notes"]))

# def render_stock_drilldown(stock_bundle: dict, unique_prefix: str = "chart"):
#     """Renders metric cards, charts, and expandable institutional-grade research panels."""
#     tech = stock_bundle["technicals"]
#     fund = stock_bundle["fundamentals"]
#     score = stock_bundle["scoring"]
#     news = stock_bundle["news"]
#     rr = score["risk_reward"]

#     st.subheader(f"📊 {stock_bundle['company_name']} ({stock_bundle['symbol']})")
#     if stock_bundle.get("special_note"):
#         st.info(stock_bundle["special_note"])

#     # Metric Cards
#     c1, c2, c3, c4, c5 = st.columns(5)
#     c1.metric("Current Price", f"₹{tech.get('cmp', 'N/A')}", f"{tech.get('day_change_pct', 0)}%")
#     c2.metric("Research Score", f"{score['total_score']} / 100", score["tier"])
#     c3.metric("52W High / Low", f"₹{tech.get('high_52w', 'N/A')}", f"Low: ₹{tech.get('low_52w', 'N/A')}")
#     c4.metric("RSI (14) & Trend", f"{tech.get('rsi_14', 'N/A')}", tech.get("trend", "N/A"))
#     c5.metric("R:R (Target 1)", f"{rr.get('rr_1', 'N/A')}x", f"SL: ₹{rr.get('stop_loss', 'N/A')}")

#     # Charts (with unique key)
#     plot_stock_charts(
#         stock_bundle["history_df"],
#         stock_bundle["symbol"],
#         chart_key=f"{unique_prefix}_{stock_bundle['symbol']}"
#     )
#     # ... (keep the rest of render_stock_drilldown unchanged) ...

#     # Expandable Panels
#     with st.expander("🏢 Fundamentals & Valuation", expanded=False):
#         if fund.get("available"):
#             if fund.get("banking_note"):
#                 st.warning(fund["banking_note"])
#             fcol1, fcol2 = st.columns(2)
#             with fcol1:
#                 st.write("**Growth & Profitability**")
#                 st.json({
#                     "Sector / Industry": f"{fund.get('sector')} | {fund.get('industry')}",
#                     "Market Cap (₹ Cr)": fund.get("market_cap_cr"),
#                     "Revenue YoY (%)": fund.get("revenue_yoy_pct"),
#                     "PAT YoY (%)": fund.get("pat_yoy_pct"),
#                     "EBITDA YoY (%)": fund.get("ebitda_yoy_pct"),
#                     "Operating Margin (%)": fund.get("operating_margin_pct"),
#                     "ROE (%)": fund.get("roe_pct"),
#                     "ROA (%)": fund.get("roa_pct"),
#                     "Debt / Equity": fund.get("debt_to_equity"),
#                     "Operating Cash Flow (₹ Cr)": fund.get("operating_cash_flow_cr"),
#                 })
#             with fcol2:
#                 st.write("**Valuation Multiples**")
#                 st.json({
#                     "Trailing P/E": fund.get("pe_trailing"),
#                     "Forward P/E": fund.get("pe_forward"),
#                     "Price / Book (P/B)": fund.get("pb_ratio"),
#                     "PEG Ratio": fund.get("peg_ratio"),
#                     "EV / EBITDA": fund.get("ev_to_ebitda"),
#                     "Dividend Yield (%)": fund.get("dividend_yield_pct"),
#                 })
#         else:
#             st.error("Fundamental data unavailable from data provider.")

#     with st.expander("📈 Technical Analysis & Trade Levels", expanded=False):
#         tcol1, tcol2 = st.columns(2)
#         with tcol1:
#             st.write("**Indicators & Moving Averages**")
#             st.json({
#                 "20 DMA": tech.get("dma_20"),
#                 "50 DMA": tech.get("dma_50"),
#                 "100 DMA": tech.get("dma_100"),
#                 "200 DMA": tech.get("dma_200"),
#                 "Dist from 52W High (%)": tech.get("dist_from_52w_high_pct"),
#                 "Dist from 52W Low (%)": tech.get("dist_from_52w_low_pct"),
#                 "MACD / Signal": f"{tech.get('macd')} / {tech.get('macd_signal')}",
#                 "Volume Trend": tech.get("volume_trend"),
#                 "Support / Resistance": f"₹{tech.get('support')} / ₹{tech.get('resistance')}",
#             })
#         with tcol2:
#             st.write("**Risk / Reward Setup**")
#             st.json(rr)

#     with st.expander("📰 Latest News & Catalysts", expanded=False):
#         if news:
#             for item in news:
#                 badge = "🟢" if "Positive" in item["classification"] else ("🔴" if "Negative" in item["classification"] else "⚪")
#                 st.markdown(f"{badge} **[{item['classification']}]** [{item['headline']}]({item['url']}) — *{item['source']} ({item['published_at']})*")
#         else:
#             st.info("No recent news items fetched.")

#     with st.expander("🏛️ Institutional Activity & Shareholding", expanded=False):
#         st.write({
#             "Promoter / Insider Holding (%)": fund.get("promoter_or_insider_pct"),
#             "Institutional Holding Total (%)": fund.get("institutional_pct"),
#             "FII vs DII Quarterly Split": "Unavailable in free Yahoo Finance API (verify via NSE/BSE Shareholding Pattern)",
#             "Promoter Pledge Data": "Unavailable in free Yahoo Finance API (verify via BSE/NSE)",
#         })

#     with st.expander("⚠️ Risks & Data Quality Warnings", expanded=False):
#         st.write("**Score Breakdown:**", score["breakdown"])
#         if score["missing_data_notes"]:
#             st.warning("Data Limitations Factored Into Score:\n- " + "\n- ".join(score["missing_data_notes"]))

def render_stock_drilldown(stock_bundle: dict, unique_prefix: str = "chart"):
    """Renders compact cards and keeps the chart tucked inside an expander for the suggested stock."""
    tech = stock_bundle["technicals"]
    fund = stock_bundle["fundamentals"]
    score = stock_bundle["scoring"]
    news = stock_bundle["news"]
    rr = score["risk_reward"]

    st.subheader(f"📊 {stock_bundle['company_name']} ({stock_bundle['symbol']})")
    if stock_bundle.get("special_note"):
        st.info(stock_bundle["special_note"])

    # Metric Cards
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Current Price", f"₹{tech.get('cmp', 'N/A')}", f"{tech.get('day_change_pct', 0)}%")
    c2.metric("Research Score", f"{score['total_score']} / 100", score["tier"])
    c3.metric("52W High / Low", f"₹{tech.get('high_52w', 'N/A')}", f"Low: ₹{tech.get('low_52w', 'N/A')}")
    c4.metric("RSI (14) & Trend", f"{tech.get('rsi_14', 'N/A')}", tech.get("trend", "N/A"))
    c5.metric("R:R (Target 1)", f"{rr.get('rr_1', 'N/A')}x", f"SL: ₹{rr.get('stop_loss', 'N/A')}")

    # Chart is collapsed by default so it only opens when you want to inspect the suggested stock
    with st.expander("📉 Price & Volume Chart", expanded=False):
        plot_stock_charts(
            stock_bundle["history_df"],
            stock_bundle["symbol"],
            chart_key=f"{unique_prefix}_{stock_bundle['symbol']}"
        )

    with st.expander("🏢 Fundamentals & Valuation", expanded=False):
        if fund.get("available"):
            if fund.get("banking_note"):
                st.warning(fund["banking_note"])
            fcol1, fcol2 = st.columns(2)
            with fcol1:
                st.json({
                    "Sector": fund.get("sector"),
                    "Market Cap (₹ Cr)": fund.get("market_cap_cr"),
                    "Revenue YoY (%)": fund.get("revenue_yoy_pct"),
                    "PAT YoY (%)": fund.get("pat_yoy_pct"),
                    "ROE (%)": fund.get("roe_pct"),
                    "Debt / Equity": fund.get("debt_to_equity"),
                })
            with fcol2:
                st.json({
                    "Trailing P/E": fund.get("pe_trailing"),
                    "Forward P/E": fund.get("pe_forward"),
                    "Price / Book": fund.get("pb_ratio"),
                    "EV / EBITDA": fund.get("ev_to_ebitda"),
                })

    with st.expander("📰 Latest News & Risks", expanded=False):
        if news:
            for item in news[:5]:
                st.markdown(f"- **[{item['classification']}]** [{item['headline']}]({item['url']}) — *{item['source']}*")
        if score["missing_data_notes"]:
            st.caption("⚠️ Data caveats: " + "; ".join(score["missing_data_notes"]))

# ---------------- SIDEBAR ---------------- #

with st.sidebar:
    st.header("⚙️ Configuration & Memory")

    # 1. Gemini API Status / Key Input (Session only, never saved to disk)
    existing_key = get_gemini_api_key()
    if existing_key:
        st.success("✅ Gemini API Key Loaded")
    else:
        st.warning("⚠️ Gemini API Key Not Found")
        user_key = st.text_input("Enter Gemini API Key (Session Only)", type="password")
        if user_key:
            os.environ["GEMINI_API_KEY"] = user_key.strip()
            st.rerun()

    # 2. Investor Preferences
    st.subheader("🎯 Investor Profile")
    risk_pref = st.selectbox("Risk Appetite", ["Conservative (Large Cap Focus)", "Moderate", "Aggressive (Growth/Midcap)"], index=1)
    holding_pref = st.selectbox("Holding Horizon", ["Swing (2-6 Weeks)", "Short-Term (1-3 Months)", "Medium-Term (6-12 Months)"], index=1)
    available_cash = st.number_input("Available Cash to Deploy (₹)", min_value=0, value=100000, step=10000)

    # 3. Portfolio Manager
    st.subheader("💼 My Portfolio")
    with st.form("add_holding_form", clear_on_submit=True):
        p_sym = st.text_input("Stock Symbol (e.g., SBIN, ITC, TCS)")
        p_qty = st.number_input("Quantity", min_value=1.0, value=10.0, step=1.0)
        p_avg = st.number_input("Avg Buy Price (₹)", min_value=1.0, value=500.0, step=5.0)
        submitted = st.form_submit_button("Save / Update Holding")
        if submitted and p_sym:
            resolved_sym, _ = resolve_ticker(p_sym)
            upsert_portfolio_item(resolved_sym, p_sym.upper(), p_qty, p_avg)
            st.success(f"Saved {resolved_sym}")

    current_holdings = get_portfolio_items()
    if current_holdings:
        for h in current_holdings:
            col_a, col_b = st.columns([4, 1])
            col_a.caption(f"**{h['symbol']}**: {h['quantity']} @ ₹{h['avg_price']}")
            if col_b.button("✖", key=f"del_{h['symbol']}"):
                delete_portfolio_item(h["symbol"])
                st.rerun()
    else:
        st.caption("No holdings added yet.")

    # 4. Past Recommendations Memory
    st.subheader("🧠 Recommendation Memory")
    recent_recs = get_recent_recommendations(limit=5)
    if recent_recs:
        for r in recent_recs:
            st.caption(f"• {r['date'][:10]} | **{r['symbol']}** (Score: {r['score']}) @ ₹{r['price_when_recommended']}")
    else:
        st.caption("No past recommendations logged yet.")

# ---------------- MAIN SCREEN ---------------- #

st.title("📈 AI Indian Stock Research Assistant")
st.caption("Evidence-driven NSE/BSE Equity Research | Powered by Python, Live Market Feeds & Google Gemini")

# Quick Action Prompt Buttons
example_prompts = [
    "Which stock should I buy today?",
    "Should I buy SBI today?",
    "Analyze Jio Platforms",
    "Compare Tata Power and NTPC",
    "Analyze my portfolio",
]
cols = st.columns(len(example_prompts))
selected_example = None
for i, ex in enumerate(example_prompts):
    if cols[i].button(ex, use_container_width=True):
        selected_example = ex

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": (
                "Welcome! Ask me about any NSE/BSE stock (e.g., *'Should I buy SBI today?'*, "
                "*'Analyze Tata Power'*, or *'Which stock should I buy today?'*). "
                "I will fetch live prices, technical indicators, financial ratios, and recent news before giving you a scored verdict."
            ),
            "bundles": [],
        }
    ]


# Render chat history
for msg_idx, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        for b_idx, b in enumerate(msg.get("bundles", [])):
            render_stock_drilldown(b, unique_prefix=f"hist_{msg_idx}_{b_idx}")

user_input = st.chat_input("Ask an Indian stock research question...") or selected_example

if user_input:
    st.session_state.messages.append({"role": "user", "content": user_input, "bundles": []})
    with st.chat_message("user"):
        st.markdown(user_input)

    with st.chat_message("assistant"):
        with st.spinner("Gathering live NSE data, technicals, financials, news & macro context..."):
            macro_context = fetch_macro_context()
            macro_news = fetch_indian_macro_news(limit=8)
            portfolio_context = evaluate_portfolio()
            memory_context = get_recent_recommendations(limit=5)
            recent_excluded = [r["symbol"] for r in memory_context[:2]]

            is_scan, is_portfolio_query, detected_symbols = detect_intent_and_tickers(user_input)

            analyzed_bundles = []
            if is_scan:
                analyzed_bundles = screen_liquid_universe(
                    macro_context,
                    exclude_symbols=recent_excluded,
                    top_n=3
                )
            elif detected_symbols:
                for sym in detected_symbols[:3]:  # Cap at 3 stocks per comparison query
                    _, note = resolve_ticker(sym.replace(".NS", ""))
                    analyzed_bundles.append(analyze_single_stock(sym, macro_context, custom_note=note))
            elif is_portfolio_query and portfolio_context.get("has_holdings"):
                for h in portfolio_context["holdings"][:5]:
                    analyzed_bundles.append(analyze_single_stock(h["symbol"], macro_context))
            else:
                # Attempt fallback resolution if user typed a single company name not in alias list
                words = [w for w in re.findall(r"[A-Za-z0-9&]+", user_input) if len(w) >= 3 and w.upper() not in {"BUY", "SELL", "HOLD", "EXIT", "STOCK", "TODAY", "ANALYZE", "SHOULD", "WHAT", "ABOUT", "PRICE", "NEAR", "HIGH"}]
                if words:
                    candidate_sym, note = resolve_ticker(words[-1])
                    test_bundle = analyze_single_stock(candidate_sym, macro_context, custom_note=note)
                    if test_bundle["technicals"].get("available"):
                        analyzed_bundles.append(test_bundle)

            # Build clean JSON payload without raw DataFrames for Gemini
            clean_candidates = []
            for b in analyzed_bundles:
                clean_candidates.append({
                    "symbol": b["symbol"],
                    "company_name": b["company_name"],
                    "special_note": b["special_note"],
                    "technicals": b["technicals"],
                    "fundamentals": b["fundamentals"],
                    "news": b["news"],
                    "scoring": b["scoring"],
                })

            llm_context = {
                "investor_preferences": {
                    "risk_appetite": risk_pref,
                    "holding_period": holding_pref,
                    "available_cash_inr": available_cash,
                },
                "macro_and_market_conditions": macro_context,
                "live_macro_and_policy_news": macro_news,
                "user_portfolio": portfolio_context,
                "previous_recommendations_memory": memory_context,
                "analyzed_stocks": clean_candidates,
            }

            ai_report = generate_research_analysis(user_input, llm_context)
            st.markdown(ai_report)

            new_msg_idx = len(st.session_state.messages)
            for b_idx, b in enumerate(analyzed_bundles):
                render_stock_drilldown(b, unique_prefix=f"new_{new_msg_idx}_{b_idx}")

            st.session_state.messages.append({
                "role": "assistant",
                "content": ai_report,
                "bundles": analyzed_bundles,
            })