"""
Đóng gói dữ liệu output từ Bộ lọc 4 Tầng 2027 thành file JSON gọn nhẹ cho ứng dụng Mobile PWA (docs/data/latest.json).
Chạy sau khi screener.py hoàn tất:
    python -m src.build_pwa_data
"""

from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pandas as pd

VN_TZ = timezone(timedelta(hours=7))


def _clean_records(df: pd.DataFrame) -> list[dict]:
    records = []
    for rec in df.to_dict(orient="records"):
        clean = {}
        for k, v in rec.items():
            if pd.isna(v):
                clean[k] = None
            elif isinstance(v, float):
                clean[k] = round(v, 2)
            else:
                clean[k] = v
        records.append(clean)
    return records


def build_pwa_data(out_dir: str = "output", pwa_dir: str = "docs") -> Path:
    out_path = Path(out_dir)
    data_dir = Path(pwa_dir) / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    meta = json.loads((out_path / "golden_basket_2027.json").read_text(encoding="utf-8"))
    all_df = pd.read_csv(out_path / "all_scored_2027.csv")
    sector_df = pd.read_csv(out_path / "sector_flow_2027.csv")

    stock_cols = [
        "ticker", "company_name", "exchange", "sector_vn", "sector_tier",
        "price_close", "market_cap_bn", "avg_val_20d_bn",
        "total_score", "score_macro", "score_smart_money", "score_fortress", "score_dividend",
        "rs_20d_vs_vni", "rs_60d_vs_vni", "pct_chg_20d", "vol_ratio_5d", "rsi_14", "dist_ma20_pct",
        "foreign_net_5d_bn", "foreign_net_20d_bn",
        "roe", "pe", "pb", "debt_to_equity_pct", "net_debt_to_equity_pct", "net_cash_bn", "cash_ratio",
        "dividend_yield_pct", "dividend_point", "financial_health_point",
        "passed_hard_gates", "gate_notes", "signal_tag", "report_period", "last_trade_date",
    ]
    existing_cols = [c for c in stock_cols if c in all_df.columns]
    all_records = _clean_records(all_df[existing_cols])
    golden_records = [r for r in all_records if r.get("passed_hard_gates") is True]

    now_vn = datetime.now(VN_TZ).strftime("%d/%m/%Y %H:%M (GMT+7)")

    payload = {
        "brand": "Created by AhTuan68",
        "updated_at_vn": now_vn,
        "updated_at_iso": datetime.now(VN_TZ).isoformat(),
        "vnindex": {
            "last_date": meta["vnindex"]["last_date"],
            "close": round(float(meta["vnindex"]["close"]), 2),
            "ret_1d": round(float(meta["vnindex"]["ret_1d"]), 2),
            "ret_5d": round(float(meta["vnindex"]["ret_5d"]), 2),
            "ret_20d": round(float(meta["vnindex"]["ret_20d"]), 2),
            "ret_60d": round(float(meta["vnindex"]["ret_60d"]), 2),
        },
        "stats": {
            "universe_valid": len(all_records),
            "golden_count": len(golden_records),
            "strong_flow_count": sum(1 for r in golden_records if "DÒNG TIỀN VÀO MẠNH" in str(r.get("signal_tag", ""))),
            "net_cash_count": sum(1 for r in golden_records if (r.get("net_debt_to_equity_pct") or 0) < 0),
            "high_div_count": sum(1 for r in golden_records if (r.get("dividend_yield_pct") or 0) >= 7.0),
        },
        "sectors": _clean_records(sector_df),
        "golden_stocks": golden_records,
        "all_stocks": all_records,
    }

    target = data_dir / "latest.json"
    target.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Đã tạo {target} ({len(golden_records)} Rổ Vàng / {len(all_records)} tổng mã, {target.stat().st_size:,} bytes)")
    return target


if __name__ == "__main__":
    build_pwa_data()
