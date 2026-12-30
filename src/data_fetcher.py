"""
Module lấy dữ liệu thị trường Việt Nam:
- Dữ liệu chỉ số VN-Index & OHLCV lịch sử từ DNSE Public Chart API (services.entrade.com.vn)
- Dữ liệu BCTC quý mới nhất (Q3/2026), tỷ lệ nợ/tiền mặt, ROE, cổ tức tiền mặt & dòng tiền khối ngoại từ Simplize API
"""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
import requests

logger = logging.getLogger(__name__)

DNSE_CHART_BASE = "https://services.entrade.com.vn/chart-api/v2/ohlcs"
SIMPLIZE_BASE = "https://api2.simplize.vn/api"

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Origin": "https://simplize.vn",
    "Referer": "https://simplize.vn/",
}


@dataclass
class StockRawData:
    ticker: str
    sector_vn: str
    exchange: str = ""
    company_name: str = ""
    industry_detail: str = ""
    industry_group: str = ""  # MANUFACTURING, BANK, INSURANCE, SECURITIES

    # Market & Valuation (latest)
    price_close: float = 0.0
    market_cap_bn: float = 0.0
    pe: float | None = None
    pb: float | None = None
    roe: float | None = None
    roa: float | None = None
    gross_margin: float | None = None
    net_margin: float | None = None
    revenue_ltm_growth: float | None = None
    net_income_ltm_growth: float | None = None
    net_income_5y_growth: float | None = None

    # Cash Dividend
    dividend_yield_pct: float = 0.0
    dividend_point: int = 0         # Thang 1-5 độ đều đặn cổ tức
    financial_health_point: int = 0 # Thang 1-5 sức khỏe tài chính

    # Balance sheet fortress (Q3/2026 - tỷ VND)
    report_period: str = ""
    total_assets_bn: float | None = None
    equity_bn: float | None = None
    cash_and_deposits_bn: float | None = None  # bs13 + bs16
    total_debt_bn: float | None = None         # bs202
    net_cash_bn: float | None = None           # (bs13 + bs16) - bs202
    debt_to_equity_pct: float | None = None    # op35
    net_debt_to_equity_pct: float | None = None  # op36 (âm = Net Cash!)
    quick_ratio: float | None = None           # op45
    cash_ratio: float | None = None            # op46

    # Price, Volume & Foreign Flow (from daily series)
    last_trade_date: str = ""
    pct_chg_1d: float = 0.0
    pct_chg_5d: float = 0.0
    pct_chg_20d: float = 0.0
    pct_chg_60d: float = 0.0
    avg_vol_20d: float = 0.0
    avg_val_20d_bn: float = 0.0
    vol_ratio_1d_vs_20d: float = 0.0
    vol_ratio_5d_vs_20d: float = 0.0
    dist_ma20_pct: float = 0.0
    dist_ma50_pct: float = 0.0
    above_ma20: bool = False
    above_ma50: bool = False
    rsi_14: float = 50.0
    foreign_net_5d_bn: float = 0.0
    foreign_net_20d_bn: float = 0.0
    foreign_buy_days_5d: int = 0

    error: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


def _compute_rsi(closes: pd.Series, period: int = 14) -> float:
    if len(closes) < period + 2:
        return 50.0
    delta = closes.diff().dropna()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean().iloc[-1]
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean().iloc[-1]
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return float(100.0 - (100.0 / (1.0 + rs)))


def fetch_vnindex_benchmark(days: int = 160) -> dict[str, float]:
    """Lấy lợi suất 5D, 20D, 60D của VN-Index từ DNSE Chart API làm chuẩn tính RS."""
    now = int(time.time())
    url = f"{DNSE_CHART_BASE}/index"
    params = {
        "symbol": "VNINDEX",
        "resolution": "1D",
        "from": now - days * 86400,
        "to": now + 86400,
    }
    resp = requests.get(url, params=params, headers={"User-Agent": DEFAULT_HEADERS["User-Agent"]}, timeout=12)
    resp.raise_for_status()
    data = resp.json()
    closes = pd.Series(data.get("c", []), dtype=float)
    timestamps = data.get("t", [])
    if len(closes) < 62:
        raise ValueError(f"VNINDEX data too short: {len(closes)} bars")

    last_date = pd.to_datetime(timestamps[-1], unit="s").strftime("%Y-%m-%d")
    last_close = float(closes.iloc[-1])

    def _ret(n: int) -> float:
        base = float(closes.iloc[-(n + 1)])
        return ((last_close / base) - 1.0) * 100.0 if base else 0.0

    return {
        "last_date": last_date,
        "close": last_close,
        "ret_1d": _ret(1),
        "ret_5d": _ret(5),
        "ret_20d": _ret(20),
        "ret_60d": _ret(60),
    }


def fetch_single_stock(ticker: str, sector_vn: str, session: requests.Session | None = None) -> StockRawData:
    """Lấy đầy đủ dữ liệu cơ bản, BCTC Q3/2026 và chuỗi giá + khối ngoại 65 phiên cho 1 mã."""
    s = session or requests.Session()
    result = StockRawData(ticker=ticker, sector_vn=sector_vn)

    try:
        # 1) Summary: valuation, ROE, dividend yield, sector info
        r_sum = s.get(f"{SIMPLIZE_BASE}/company/summary/{ticker}", headers=DEFAULT_HEADERS, timeout=10)
        if r_sum.status_code != 200:
            result.error = f"summary HTTP {r_sum.status_code}"
            return result
        d_sum = (r_sum.json() or {}).get("data") or {}
        if not d_sum:
            result.error = "empty summary"
            return result

        result.exchange = str(d_sum.get("stockExchange") or "")
        result.company_name = str(d_sum.get("nameVi") or d_sum.get("name") or ticker)
        result.industry_detail = str(d_sum.get("industryActivity") or d_sum.get("bcEconomicSectorName") or "")
        result.industry_group = str(d_sum.get("bcIndustryGroupType") or "")
        result.price_close = float(d_sum.get("priceClose") or 0.0)
        result.market_cap_bn = float(d_sum.get("marketCap") or 0.0) / 1e9
        result.pe = float(d_sum["peRatio"]) if d_sum.get("peRatio") is not None else None
        result.pb = float(d_sum["pbRatio"]) if d_sum.get("pbRatio") is not None else None
        result.roe = float(d_sum["roe"]) if d_sum.get("roe") is not None else None
        result.roa = float(d_sum["roa"]) if d_sum.get("roa") is not None else None
        result.revenue_ltm_growth = float(d_sum["revenueLtmGrowth"]) if d_sum.get("revenueLtmGrowth") is not None else None
        result.net_income_ltm_growth = float(d_sum["netIncomeLtmGrowth"]) if d_sum.get("netIncomeLtmGrowth") is not None else None
        result.net_income_5y_growth = float(d_sum["netIncome5yGrowth"]) if d_sum.get("netIncome5yGrowth") is not None else None
        result.dividend_yield_pct = float(d_sum.get("dividendYieldCurrent") or 0.0)
        result.dividend_point = int(d_sum.get("dividendPoint") or 0)
        result.financial_health_point = int(d_sum.get("financialHealthPoint") or 0)

        # 2) Latest quarterly financial ratios & balance sheet (Q3/2026)
        r_fi = s.get(f"{SIMPLIZE_BASE}/company/fi/ratio/{ticker}?period=Q&size=2", headers=DEFAULT_HEADERS, timeout=10)
        if r_fi.status_code == 200:
            fi_data = (r_fi.json() or {}).get("data") or {}
            if fi_data.get("industryGroup"):
                result.industry_group = str(fi_data["industryGroup"])
            items = fi_data.get("items") or []
            if items:
                it = items[0]
                result.report_period = str(it.get("periodDateName") or "")
                bs1 = it.get("bs1")
                bs10 = it.get("bs10")
                bs13 = it.get("bs13") or 0.0
                bs16 = it.get("bs16") or 0.0
                bs202 = it.get("bs202") or 0.0

                result.total_assets_bn = float(bs1) / 1e9 if bs1 is not None else None
                result.equity_bn = float(bs10) / 1e9 if bs10 is not None else None
                result.cash_and_deposits_bn = float(bs13 + bs16) / 1e9
                result.total_debt_bn = float(bs202) / 1e9
                result.net_cash_bn = (float(bs13 + bs16) - float(bs202)) / 1e9

                if it.get("op35") is not None:
                    result.debt_to_equity_pct = float(it["op35"])
                elif result.equity_bn and result.equity_bn > 0:
                    result.debt_to_equity_pct = (result.total_debt_bn / result.equity_bn) * 100.0

                if it.get("op36") is not None:
                    result.net_debt_to_equity_pct = float(it["op36"])
                elif result.equity_bn and result.equity_bn > 0:
                    result.net_debt_to_equity_pct = (-result.net_cash_bn / result.equity_bn) * 100.0

                if it.get("op45") is not None:
                    result.quick_ratio = float(it["op45"])
                if it.get("op46") is not None:
                    result.cash_ratio = float(it["op46"])
                if it.get("op7") is not None:
                    result.gross_margin = float(it["op7"])
                if it.get("op16") is not None:
                    result.net_margin = float(it["op16"])
                if result.roe is None and it.get("op17") is not None:
                    result.roe = float(it["op17"])

        # 3) Daily OHLCV + Foreign Net Flow (65 trading sessions)
        r_px = s.get(
            f"{SIMPLIZE_BASE}/historical/quote/prices/{ticker}?page=0&size=65",
            headers=DEFAULT_HEADERS,
            timeout=10,
        )
        if r_px.status_code == 200:
            rows = (r_px.json() or {}).get("data") or []
            if len(rows) >= 22:
                df = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
                closes = df["priceClose"].astype(float)
                vols = df["volume"].astype(float)
                fnbsv = df["fnbsv"].fillna(0.0).astype(float) if "fnbsv" in df.columns else pd.Series(0.0, index=df.index)

                # Nếu phiên cuối là intraday đầu giờ sáng (vol < 25% TB20 và ngày mới hơn),
                # dùng phiên đóng cửa gần nhất cho chỉ số vol_ratio để không bị méo thanh khoản giữa phiên.
                last_close = float(closes.iloc[-1])
                if last_close > 0:
                    result.price_close = last_close
                result.last_trade_date = pd.to_datetime(int(df["date"].iloc[-1]), unit="s").strftime("%Y-%m-%d")

                def _pct(n: int) -> float:
                    if len(closes) <= n:
                        return 0.0
                    base = float(closes.iloc[-(n + 1)])
                    return ((last_close / base) - 1.0) * 100.0 if base > 0 else 0.0

                result.pct_chg_1d = _pct(1)
                result.pct_chg_5d = _pct(5)
                result.pct_chg_20d = _pct(20)
                result.pct_chg_60d = _pct(min(60, len(closes) - 1))

                # Chọn khung 20 phiên hoàn chỉnh (bỏ thanh cuối nếu là phiên sáng chưa kết phiên)
                last_vol = float(vols.iloc[-1])
                prev_20_avg = float(vols.iloc[-21:-1].mean()) if len(vols) >= 21 else float(vols.mean())
                is_partial_intraday = prev_20_avg > 0 and last_vol < 0.35 * prev_20_avg

                if is_partial_intraday and len(vols) >= 22:
                    eval_vols = vols.iloc[:-1]
                    eval_closes = closes.iloc[:-1]
                else:
                    eval_vols = vols
                    eval_closes = closes

                avg_vol_20 = float(eval_vols.tail(20).mean())
                avg_val_20 = float((eval_vols.tail(20) * eval_closes.tail(20)).mean())
                result.avg_vol_20d = avg_vol_20
                result.avg_val_20d_bn = avg_val_20 / 1e9
                if avg_vol_20 > 0:
                    result.vol_ratio_1d_vs_20d = float(eval_vols.iloc[-1]) / avg_vol_20
                    result.vol_ratio_5d_vs_20d = float(eval_vols.tail(5).mean()) / avg_vol_20

                ma20 = float(closes.tail(20).mean())
                ma50 = float(closes.tail(50).mean()) if len(closes) >= 50 else ma20
                result.above_ma20 = last_close >= ma20
                result.above_ma50 = last_close >= ma50
                result.dist_ma20_pct = ((last_close / ma20) - 1.0) * 100.0 if ma20 > 0 else 0.0
                result.dist_ma50_pct = ((last_close / ma50) - 1.0) * 100.0 if ma50 > 0 else 0.0
                result.rsi_14 = _compute_rsi(closes, 14)

                # Foreign flow (tỷ VND)
                recent_5_fn = fnbsv.tail(5)
                result.foreign_net_5d_bn = float(recent_5_fn.sum()) / 1e9
                result.foreign_net_20d_bn = float(fnbsv.tail(20).sum()) / 1e9
                result.foreign_buy_days_5d = int((recent_5_fn > 0).sum())

    except Exception as exc:
        result.error = str(exc)
        logger.warning("Error fetching %s: %s", ticker, exc)

    return result


def fetch_universe(ticker_to_sector: dict[str, str], max_workers: int = 10) -> list[StockRawData]:
    """Quét song song toàn bộ rổ cổ phiếu với kết nối keep-alive."""
    results: list[StockRawData] = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(fetch_single_stock, ticker, sector): ticker
            for ticker, sector in ticker_to_sector.items()
        }
        for fut in as_completed(futures):
            results.append(fut.result())
    return results
