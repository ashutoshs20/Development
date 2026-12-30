import io
import json
import os
import smtplib
import time
from datetime import datetime, timezone, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import yfinance as yf

# --- Strategy 1: Daily Supertrend (10, 3.0) filtered by Weekly Supertrend (10, 3.0) ---
MTF_ST_ATR_LEN = 10
MTF_ST_FACTOR = 3.0
MIN_DAILY_BARS = 100   # Minimum daily bars so weekly ATR(10) has enough warmup (~20+ weeks)
MIN_WEEKLY_BARS = 20

# --- Strategy 2: 200 DMA + Supertrend (10, 3.5) ---
DMA_ST_ATR_LEN = 10
DMA_ST_FACTOR = 3.5
SMA_SLOW_LEN = 200
SLOPE_LOOKBACK = 20
EXIT_BUF_PCT = 3.0
CONFIRM_BARS = 3

SEND_DAILY_SUMMARY = os.getenv("SEND_DAILY_SUMMARY", "false").lower() == "true"
WATCHLIST_PATH = Path(__file__).resolve().parent / "watchlist.json"
NIFTY_500_CSV_URL = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"
BATCH_SIZE = 75


def load_watchlist(path: Path = WATCHLIST_PATH) -> dict[str, list[str]]:
    """Load watchlist tickers from external JSON file."""
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data


def load_nifty500_tickers(fallback_path: Path = WATCHLIST_PATH) -> dict[str, list[str]]:
    """Fetch all Nifty 500 constituents from NSE Indices as Yahoo Finance (.NS -> .BO) candidates."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "text/csv,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Referer": "https://www.niftyindices.com/",
    }
    try:
        resp = requests.get(NIFTY_500_CSV_URL, headers=headers, timeout=15)
        resp.raise_for_status()
        df = pd.read_csv(io.StringIO(resp.text))
        if "Symbol" not in df.columns:
            raise ValueError(f"Missing 'Symbol' column in CSV. Columns: {list(df.columns)}")

        has_company = "Company Name" in df.columns
        watchlist: dict[str, list[str]] = {}
        seen_symbols: set[str] = set()

        for _, row in df.iterrows():
            raw_sym = row.get("Symbol")
            if pd.isna(raw_sym):
                continue
            sym = str(raw_sym).strip()
            if not sym or sym in seen_symbols:
                continue
            seen_symbols.add(sym)

            raw_name = row.get("Company Name") if has_company else None
            name = (
                str(raw_name).strip()
                if raw_name is not None and not pd.isna(raw_name) and str(raw_name).strip()
                else sym
            )
            watchlist[name] = [f"{sym}.NS", f"{sym}.BO"]

        if len(watchlist) >= 490:
            print(f"Loaded {len(watchlist)} tickers from Nifty 500.")
            return watchlist
        raise ValueError(f"Unexpected ticker count: {len(watchlist)}")
    except Exception as e:
        print(f"Nifty 500 fetch failed ({e}). Falling back to {fallback_path}.")
        return load_watchlist(fallback_path)


def _extract_ticker_df(raw: pd.DataFrame, ticker: str, single_ticker: bool) -> pd.DataFrame:
    """Safely extract OHLCV DataFrame for a single ticker from a yf.download() result."""
    if raw is None or raw.empty:
        return pd.DataFrame()
    try:
        if single_ticker:
            df = raw.copy()
            if isinstance(df.columns, pd.MultiIndex):
                if ticker in df.columns.get_level_values(0):
                    df = df[ticker]
                else:
                    df.columns = df.columns.get_level_values(0)
        elif isinstance(raw.columns, pd.MultiIndex):
            if ticker not in raw.columns.get_level_values(0):
                return pd.DataFrame()
            df = raw[ticker].copy()
        else:
            return pd.DataFrame()

        needed = ["Open", "High", "Low", "Close", "Volume"]
        if not all(col in df.columns for col in needed):
            return pd.DataFrame()
        df = df[needed].dropna()
        return df if not df.empty else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def _batch_download(tickers: list[str], period: str, chunk_size: int) -> dict[str, pd.DataFrame]:
    """Download OHLCV data in chunks using yfinance threaded batching."""
    data_map: dict[str, pd.DataFrame] = {}
    unique_tickers = list(dict.fromkeys(tickers))
    for i in range(0, len(unique_tickers), chunk_size):
        chunk = unique_tickers[i:i + chunk_size]
        single = len(chunk) == 1
        try:
            raw = yf.download(
                chunk if not single else chunk[0],
                period=period,
                interval="1d",
                group_by="ticker",
                auto_adjust=True,
                progress=False,
                threads=True,
            )
        except Exception as e:
            print(f"Batch download failed for chunk {i // chunk_size + 1} ({e}).")
            continue

        for ticker in chunk:
            df = _extract_ticker_df(raw, ticker, single_ticker=single)
            if not df.empty:
                data_map[ticker] = df
    return data_map


def fetch_ohlc_batch(
    watchlist: dict[str, list[str]],
    period: str = "2y",
    chunk_size: int = BATCH_SIZE,
) -> dict[str, tuple[str | None, pd.DataFrame]]:
    """Batch-fetch daily OHLCV for all stocks with .NS -> .BO fallback."""
    primary_tickers = [cands[0] for cands in watchlist.values() if cands]
    print(f"Downloading {len(primary_tickers)} primary tickers in chunks of {chunk_size}...")
    fetched = _batch_download(primary_tickers, period=period, chunk_size=chunk_size)

    missing_secondaries: list[str] = []
    for cands in watchlist.values():
        if len(cands) > 1 and cands[0] not in fetched:
            missing_secondaries.extend(cands[1:])

    if missing_secondaries:
        print(f"Retrying {len(missing_secondaries)} fallback tickers...")
        fetched.update(_batch_download(missing_secondaries, period=period, chunk_size=chunk_size))

    results: dict[str, tuple[str | None, pd.DataFrame]] = {}
    for name, cands in watchlist.items():
        matched_ticker: str | None = None
        matched_df = pd.DataFrame()
        for ticker in cands:
            if ticker in fetched:
                matched_ticker = ticker
                matched_df = fetched[ticker]
                break
        results[name] = (matched_ticker, matched_df)
    return results


def compute_supertrend(df: pd.DataFrame, period: int = 10, factor: float = 3.0) -> pd.DataFrame:
    """Computes Supertrend using Wilder's RMA for ATR (matches TradingView ta.supertrend)."""
    high = df["High"]
    low = df["Low"]
    close = df["Close"]
    prev_close = close.shift(1)

    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)

    atr = tr.ewm(alpha=1 / period, adjust=False).mean()
    hl2 = (high + low) / 2.0

    basic_upper = hl2 + (factor * atr)
    basic_lower = hl2 - (factor * atr)

    final_upper = np.zeros(len(df))
    final_lower = np.zeros(len(df))
    direction = np.ones(len(df), dtype=int)  # 1 = Green/Bullish, -1 = Red/Bearish
    st_val = np.zeros(len(df))

    for i in range(len(df)):
        if i == 0:
            final_upper[i] = basic_upper.iloc[i]
            final_lower[i] = basic_lower.iloc[i]
            direction[i] = 1
            st_val[i] = final_lower[i]
            continue

        if basic_upper.iloc[i] < final_upper[i - 1] or close.iloc[i - 1] > final_upper[i - 1]:
            final_upper[i] = basic_upper.iloc[i]
        else:
            final_upper[i] = final_upper[i - 1]

        if basic_lower.iloc[i] > final_lower[i - 1] or close.iloc[i - 1] < final_lower[i - 1]:
            final_lower[i] = basic_lower.iloc[i]
        else:
            final_lower[i] = final_lower[i - 1]

        if direction[i - 1] == -1 and close.iloc[i] > final_upper[i - 1]:
            direction[i] = 1
        elif direction[i - 1] == 1 and close.iloc[i] < final_lower[i - 1]:
            direction[i] = -1
        else:
            direction[i] = direction[i - 1]

        st_val[i] = final_lower[i] if direction[i] == 1 else final_upper[i]

    out = df.copy()
    out["ST_Value"] = st_val
    out["ST_Dir"] = direction
    return out


def resample_weekly(df: pd.DataFrame) -> pd.DataFrame:
    """Resample daily OHLCV into weekly (Mon-Fri) bars."""
    return (
        df.resample("W-FRI")
        .agg(
            {
                "Open": "first",
                "High": "max",
                "Low": "min",
                "Close": "last",
                "Volume": "sum",
            }
        )
        .dropna()
    )


def evaluate_mtf_supertrend(name: str, ticker: str | None, df: pd.DataFrame, fallback_ticker: str) -> dict:
    """Strategy 1: Daily Supertrend (10, 3) filtered by Weekly Supertrend (10, 3)."""
    if ticker is None or df.empty:
        return {"name": name, "ticker": fallback_ticker, "status": "DATA_ERROR", "signal": None}

    if len(df) < MIN_DAILY_BARS:
        last_close = df["Close"].iloc[-1]
        return {
            "name": name,
            "ticker": ticker,
            "close": round(float(last_close), 2),
            "status": f"RECENT_IPO ({len(df)}/{MIN_DAILY_BARS} bars)",
            "signal": None,
        }

    weekly_df = resample_weekly(df)
    if len(weekly_df) < MIN_WEEKLY_BARS:
        last_close = df["Close"].iloc[-1]
        return {
            "name": name,
            "ticker": ticker,
            "close": round(float(last_close), 2),
            "status": f"RECENT_IPO ({len(weekly_df)}/{MIN_WEEKLY_BARS} wks)",
            "signal": None,
        }

    daily_st = compute_supertrend(df, MTF_ST_ATR_LEN, MTF_ST_FACTOR)
    weekly_st = compute_supertrend(weekly_df, MTF_ST_ATR_LEN, MTF_ST_FACTOR)

    weekly_aligned = weekly_st[["ST_Dir", "ST_Value"]].copy()
    week_labels = df.index + pd.to_timedelta((4 - df.index.weekday) % 7, unit="D")
    daily_st["W_ST_Dir"] = weekly_aligned["ST_Dir"].reindex(week_labels).ffill().to_numpy()
    daily_st["W_ST_Value"] = weekly_aligned["ST_Value"].reindex(week_labels).ffill().to_numpy()

    daily_st["BuyState"] = (daily_st["ST_Dir"] == 1) & (daily_st["W_ST_Dir"] == 1)

    curr = daily_st.iloc[-1]
    prev = daily_st.iloc[-2]

    signal = None
    if curr["BuyState"] and not prev["BuyState"]:
        signal = "FRESH BUY"
    elif curr["ST_Dir"] == -1 and prev["ST_Dir"] == 1:
        signal = "EXIT (Daily ST Red)"

    if curr["BuyState"]:
        status = "BUY ZONE (D+W GREEN)"
    elif curr["ST_Dir"] == 1 and curr["W_ST_Dir"] == -1:
        status = "D GREEN / W RED (WAIT)"
    elif curr["ST_Dir"] == -1 and curr["W_ST_Dir"] == 1:
        status = "D RED / W GREEN (CASH)"
    else:
        status = "D+W RED (CASH)"

    close_val = float(curr["Close"])
    d_st_val = float(curr["ST_Value"])
    w_st_val = float(curr["W_ST_Value"])
    stop_dist_pct = ((close_val / d_st_val) - 1) * 100 if d_st_val else 0.0

    return {
        "name": name,
        "ticker": ticker,
        "date": daily_st.index[-1].strftime("%Y-%m-%d"),
        "close": round(close_val, 2),
        "daily_st": round(d_st_val, 2),
        "daily_dir": "GREEN" if int(curr["ST_Dir"]) == 1 else "RED",
        "weekly_st": round(w_st_val, 2),
        "weekly_dir": "GREEN" if int(curr["W_ST_Dir"]) == 1 else "RED",
        "stop_dist_pct": round(stop_dist_pct, 1),
        "status": status,
        "signal": signal,
    }


def evaluate_dma_supertrend(name: str, ticker: str | None, df: pd.DataFrame, fallback_ticker: str) -> dict:
    """Strategy 2: 200 DMA + Supertrend (10, 3.5) with 20-bar slope and 3-day 3%-buffer exit floor."""
    if ticker is None or df.empty:
        return {"name": name, "ticker": fallback_ticker, "status": "DATA_ERROR", "signal": None}

    min_bars = SMA_SLOW_LEN + SLOPE_LOOKBACK + 2
    if len(df) < min_bars:
        last_close = df["Close"].iloc[-1]
        return {
            "name": name,
            "ticker": ticker,
            "close": round(float(last_close), 2),
            "status": f"RECENT_IPO ({len(df)}/{min_bars} bars)",
            "signal": None,
        }

    st_df = compute_supertrend(df, DMA_ST_ATR_LEN, DMA_ST_FACTOR)
    st_df["SMA200"] = st_df["Close"].rolling(SMA_SLOW_LEN).mean()
    st_df["ExitFloor"] = st_df["SMA200"] * (1.0 - EXIT_BUF_PCT / 100.0)
    st_df["MacroOK"] = (st_df["Close"] > st_df["SMA200"]) & (
        st_df["SMA200"] > st_df["SMA200"].shift(SLOPE_LOOKBACK)
    )
    st_df["BuyState"] = (st_df["ST_Dir"] == 1) & st_df["MacroOK"]

    below_floor = (st_df["Close"] < st_df["ExitFloor"]).astype(int)
    consec_below = below_floor.groupby((below_floor != below_floor.shift()).cumsum()).cumsum()
    st_df["FloorBroken"] = consec_below >= CONFIRM_BARS

    curr = st_df.iloc[-1]
    prev = st_df.iloc[-2]

    signal = None
    if curr["BuyState"] and not prev["BuyState"]:
        signal = "FRESH BUY"
    elif curr["ST_Dir"] == -1 and prev["ST_Dir"] == 1:
        signal = "EXIT (ST Flip)"
    elif curr["FloorBroken"] and not prev["FloorBroken"]:
        signal = "EXIT (200 DMA Broken)"

    status = (
        "IN UPTREND"
        if curr["BuyState"]
        else ("ST BULL / MACRO OFF" if curr["ST_Dir"] == 1 else "BEARISH / CASH")
    )

    return {
        "name": name,
        "ticker": ticker,
        "date": st_df.index[-1].strftime("%Y-%m-%d"),
        "close": round(float(curr["Close"]), 2),
        "sma200": round(float(curr["SMA200"]), 2),
        "st_val": round(float(curr["ST_Value"]), 2),
        "dist_200_pct": round(((float(curr["Close"]) / float(curr["SMA200"])) - 1) * 100, 1),
        "status": status,
        "signal": signal,
    }


def send_email(subject: str, body_text: str) -> bool:
    smtp_user = os.getenv("SMTP_USER")
    smtp_pass = os.getenv("SMTP_PASS")
    alert_to = os.getenv("ALERT_TO")
    if not (smtp_user and smtp_pass and alert_to):
        print("Email secrets not configured. Skipping email.")
        return False

    msg = MIMEMultipart()
    msg["From"] = smtp_user
    msg["To"] = alert_to
    msg["Subject"] = subject
    msg.attach(MIMEText(body_text, "plain"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(smtp_user, smtp_pass)
        server.send_message(msg)
    return True


def _chunk_text(text: str, limit: int = 3900) -> list[str]:
    """Split text cleanly on line boundaries so each chunk stays under Telegram's 4096-char limit."""
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for line in text.splitlines(keepends=True):
        if len(line) > limit:
            if current:
                chunks.append("".join(current))
                current, current_len = [], 0
            for i in range(0, len(line), limit):
                chunks.append(line[i:i + limit])
            continue
        if current_len + len(line) > limit and current:
            chunks.append("".join(current))
            current, current_len = [], 0
        current.append(line)
        current_len += len(line)

    if current:
        chunks.append("".join(current))
    return chunks


def send_telegram(subject: str, body_text: str, max_retries: int = 3) -> bool:
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not (bot_token and chat_id):
        print("Telegram secrets not configured. Skipping Telegram.")
        return False

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    full_text = f"{subject}\n\n{body_text}"
    chunks = _chunk_text(full_text, limit=3900)

    with requests.Session() as session:
        for idx, chunk in enumerate(chunks):
            payload = {"chat_id": chat_id, "text": chunk}
            last_err: Exception | None = None
            for attempt in range(1, max_retries + 1):
                try:
                    resp = session.post(url, json=payload, timeout=20)
                    if resp.status_code == 429:
                        retry_after = resp.json().get("parameters", {}).get("retry_after", 2 * attempt)
                        time.sleep(retry_after)
                        continue
                    resp.raise_for_status()
                    last_err = None
                    break
                except Exception as e:
                    last_err = e
                    if attempt < max_retries:
                        wait = 2 ** attempt
                        print(f"Telegram send attempt {attempt} failed ({e}). Retrying in {wait}s...")
                        time.sleep(wait)
            if last_err is not None:
                raise RuntimeError(f"Telegram API failed after {max_retries} attempts: {last_err}") from last_err
            if idx < len(chunks) - 1:
                time.sleep(1.0)
    return True


def build_mtf_sections(results: list[dict], run_date: str) -> tuple[list[str], list[str], list[dict], list[dict]]:
    fresh_buys = [r for r in results if r["signal"] == "FRESH BUY"]
    fresh_exits = [r for r in results if r["signal"] and r["signal"].startswith("EXIT")]

    signal_lines = [f"[1] Daily ST (10, 3) + Weekly ST (10, 3) Scan — {run_date}\n"]
    if fresh_buys:
        signal_lines.append("=== FRESH BUY SIGNALS (DAILY + WEEKLY GREEN) ===")
        for r in fresh_buys:
            signal_lines.append(
                f"BUY  | {r['name']} ({r['ticker']}) | Close: Rs {r['close']} "
                f"| D-ST(Stop): Rs {r['daily_st']} ({r['stop_dist_pct']:+.1f}%) "
                f"| W-ST: Rs {r['weekly_st']}"
            )
        signal_lines.append("")

    if fresh_exits:
        signal_lines.append("=== FRESH EXIT SIGNALS (DAILY ST TURNED RED) ===")
        for r in fresh_exits:
            signal_lines.append(
                f"{r['signal']} | {r['name']} ({r['ticker']}) | Close: Rs {r['close']} "
                f"| D-ST: Rs {r['daily_st']} | W-ST: Rs {r['weekly_st']} ({r['weekly_dir']})"
            )
        signal_lines.append("")

    if not fresh_buys and not fresh_exits:
        signal_lines.append("No fresh BUY/EXIT signals today.\n")

    buy_zone_count = sum(1 for r in results if r["status"] == "BUY ZONE (D+W GREEN)")
    d_only_count = sum(1 for r in results if r["status"] == "D GREEN / W RED (WAIT)")
    w_only_count = sum(1 for r in results if r["status"] == "D RED / W GREEN (CASH)")
    both_red_count = sum(1 for r in results if r["status"] == "D+W RED (CASH)")
    ipo_count = sum(1 for r in results if r["status"].startswith("RECENT_IPO"))
    err_count = sum(1 for r in results if r["status"] == "DATA_ERROR")

    telegram_lines = list(signal_lines)
    telegram_lines.append("=== MTF ST MARKET BREADTH ===")
    telegram_lines.append(
        f"Total: {len(results)} | D+W GREEN: {buy_zone_count} | "
        f"D GREEN/W RED: {d_only_count} | D RED/W GREEN: {w_only_count} | "
        f"D+W RED: {both_red_count} | RECENT IPO: {ipo_count} | DATA ERROR: {err_count}"
    )

    full_lines = list(signal_lines)
    full_lines.append("=== MTF ST FULL WATCHLIST STATUS ===")
    for r in results:
        if "daily_st" in r:
            full_lines.append(
                f"{r['name']:30s} | {r['ticker']:14s} | Rs {r['close']:8.2f} "
                f"| D-ST: Rs {r['daily_st']:8.2f} ({r['stop_dist_pct']:+5.1f}%) "
                f"| W-ST: {r['weekly_dir']:5s} | {r['status']}"
            )
        else:
            full_lines.append(f"{r['name']:30s} | {r['ticker']:14s} | {r['status']}")

    return telegram_lines, full_lines, fresh_buys, fresh_exits


def build_dma_sections(results: list[dict], run_date: str) -> tuple[list[str], list[str], list[dict], list[dict]]:
    fresh_buys = [r for r in results if r["signal"] == "FRESH BUY"]
    fresh_exits = [r for r in results if r["signal"] and r["signal"].startswith("EXIT")]

    signal_lines = [f"[2] 200 DMA + Supertrend (10, 3.5) Daily Scan — {run_date}\n"]
    if fresh_buys:
        signal_lines.append("=== FRESH BUY SIGNALS (200 DMA + ST) ===")
        for r in fresh_buys:
            signal_lines.append(
                f"BUY  | {r['name']} ({r['ticker']}) | Close: Rs {r['close']} "
                f"| 200 DMA: Rs {r['sma200']} ({r['dist_200_pct']:+.1f}%) | ST: Rs {r['st_val']}"
            )
        signal_lines.append("")

    if fresh_exits:
        signal_lines.append("=== FRESH EXIT SIGNALS (200 DMA + ST) ===")
        for r in fresh_exits:
            signal_lines.append(
                f"{r['signal']} | {r['name']} ({r['ticker']}) | Close: Rs {r['close']} "
                f"| 200 DMA: Rs {r['sma200']} | ST: Rs {r['st_val']}"
            )
        signal_lines.append("")

    if not fresh_buys and not fresh_exits:
        signal_lines.append("No fresh BUY/EXIT signals today.\n")

    uptrend_count = sum(1 for r in results if r["status"] == "IN UPTREND")
    st_bull_count = sum(1 for r in results if r["status"] == "ST BULL / MACRO OFF")
    bearish_count = sum(1 for r in results if r["status"] == "BEARISH / CASH")
    ipo_count = sum(1 for r in results if r["status"].startswith("RECENT_IPO"))
    err_count = sum(1 for r in results if r["status"] == "DATA_ERROR")

    telegram_lines = list(signal_lines)
    telegram_lines.append("=== 200 DMA + ST MARKET BREADTH ===")
    telegram_lines.append(
        f"Total: {len(results)} | IN UPTREND: {uptrend_count} | "
        f"ST BULL/MACRO OFF: {st_bull_count} | BEARISH/CASH: {bearish_count} | "
        f"RECENT IPO: {ipo_count} | DATA ERROR: {err_count}"
    )

    full_lines = list(signal_lines)
    full_lines.append("=== 200 DMA + ST FULL WATCHLIST STATUS ===")
    for r in results:
        if "sma200" in r:
            full_lines.append(
                f"{r['name']:30s} | {r['ticker']:14s} | Rs {r['close']:8.2f} "
                f"| 200D: {r['dist_200_pct']:+5.1f}% | {r['status']}"
            )
        else:
            full_lines.append(f"{r['name']:30s} | {r['ticker']:14s} | {r['status']}")

    return telegram_lines, full_lines, fresh_buys, fresh_exits


def main():
    ist = timezone(timedelta(hours=5, minutes=30))
    run_date = datetime.now(ist).strftime("%d %b %Y")

    watchlist = load_nifty500_tickers()
    ohlc_data = fetch_ohlc_batch(watchlist)

    mtf_results = [
        evaluate_mtf_supertrend(name, ohlc_data[name][0], ohlc_data[name][1], cands[0])
        for name, cands in watchlist.items()
    ]
    dma_results = [
        evaluate_dma_supertrend(name, ohlc_data[name][0], ohlc_data[name][1], cands[0])
        for name, cands in watchlist.items()
    ]

    mtf_tg, mtf_full, mtf_buys, mtf_exits = build_mtf_sections(mtf_results, run_date)
    dma_tg, dma_full, dma_buys, dma_exits = build_dma_sections(dma_results, run_date)

    separator = "\n\n" + ("=" * 60) + "\n\n"
    telegram_report = "\n".join(mtf_tg) + separator + "\n".join(dma_tg)
    report = "\n".join(mtf_full) + separator + "\n".join(dma_full)
    print(report)

    has_signals = bool(mtf_buys or mtf_exits or dma_buys or dma_exits)
    if has_signals or SEND_DAILY_SUMMARY:
        tag = (
            f"MTF {len(mtf_buys)}B/{len(mtf_exits)}E | 200DMA {len(dma_buys)}B/{len(dma_exits)}E"
            if has_signals
            else "Daily Summary"
        )
        subject = f"[Stock Alert] {tag} — {run_date}"
        if send_email(subject, report):
            print("\nEmail sent successfully.")
        if send_telegram(subject, telegram_report):
            print("Telegram alert sent successfully.")
    else:
        print("\nNo fresh signals today. Skipping notifications.")


if __name__ == "__main__":
    main()
