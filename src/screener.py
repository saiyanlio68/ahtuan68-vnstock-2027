"""
CLI chạy Bộ lọc 4 Tầng 2027 trên dữ liệu thị trường thực tế và xuất kết quả JSON/CSV.
Chạy:
    python -m src.screener --top 25
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime
from pathlib import Path

import pandas as pd

from config.universe_2027 import TICKER_TO_SECTOR
from src.data_fetcher import fetch_universe, fetch_vnindex_benchmark
from src.scorer import score_stock, summarize_sector_flow

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def run_screen(top_n: int = 25, out_dir: str = "output") -> dict:
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    logger.info("Đang lấy dữ liệu chuẩn VN-Index từ DNSE Chart API...")
    vni = fetch_vnindex_benchmark()
    logger.info(
        "VN-Index (%s): %.2f | 1D: %+.2f%% | 5D: %+.2f%% | 20D: %+.2f%% | 60D: %+.2f%%",
        vni["last_date"],
        vni["close"],
        vni["ret_1d"],
        vni["ret_5d"],
        vni["ret_20d"],
        vni["ret_60d"],
    )

    logger.info("Đang quét %d cổ phiếu across %d nhóm ngành...", len(TICKER_TO_SECTOR), len(set(TICKER_TO_SECTOR.values())))
    raw_list = fetch_universe(TICKER_TO_SECTOR, max_workers=12)
    valid_raw = [r for r in raw_list if r.error is None and r.price_close > 0]
    failed = [r.ticker for r in raw_list if r.error is not None or r.price_close <= 0]
    logger.info("Quét thành công: %d/%d mã (lỗi/thiếu data: %d)", len(valid_raw), len(raw_list), len(failed))

    scored = [score_stock(r, vni) for r in valid_raw]
    scored_sorted = sorted(scored, key=lambda x: (x.passed_hard_gates, x.total_score), reverse=True)

    golden = [s for s in scored_sorted if s.passed_hard_gates]
    top_golden = golden[:top_n]
    sector_df = summarize_sector_flow(scored_sorted)

    # Save CSVs & JSON
    all_df = pd.DataFrame([s.__dict__ for s in scored_sorted])
    golden_df = pd.DataFrame([s.__dict__ for s in golden])

    all_df.to_csv(out_path / "all_scored_2027.csv", index=False, encoding="utf-8-sig")
    golden_df.to_csv(out_path / "golden_basket_2027.csv", index=False, encoding="utf-8-sig")
    sector_df.to_csv(out_path / "sector_flow_2027.csv", index=False, encoding="utf-8-sig")

    summary_payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "vnindex": vni,
        "universe_total": len(raw_list),
        "universe_valid": len(valid_raw),
        "golden_count": len(golden),
        "failed_tickers": failed,
        "sector_flow": sector_df.to_dict(orient="records"),
        "golden_basket": [s.__dict__ for s in top_golden],
        "golden_tickers_watchlist": [s.ticker for s in top_golden],
    }
    (out_path / "golden_basket_2027.json").write_text(
        json.dumps(summary_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Console preview
    print("\n=== DÒNG TIỀN & SỨC MẠNH NHÓM NGÀNH (XẾP THEO RS 20 PHIÊN) ===")
    print(
        sector_df[["Ngành", "Tier_2027", "Số_mã_đạt_Rổ_Vàng", "RS_20D_TB_%", "Khối_ngoại_5D_tỷ", "Cổ_tức_TM_TB_%", "Mã_dẫn_dắt_RS"]]
        .to_string(index=False)
    )

    print(f"\n=== TOP {len(top_golden)} RỔ VÀNG 2027 (TỔNG {len(golden)} MÃ ĐẠT CHUẨN LỌC CỨNG) ===")
    cols = [
        "ticker", "sector_vn", "price_close", "total_score",
        "score_macro", "score_smart_money", "score_fortress", "score_dividend",
        "rs_20d_vs_vni", "foreign_net_5d_bn", "roe", "pe", "net_debt_to_equity_pct",
        "dividend_yield_pct", "signal_tag",
    ]
    print(pd.DataFrame([s.__dict__ for s in top_golden])[cols].to_string(index=False))
    return summary_payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Bộ lọc cổ phiếu Việt Nam 4 Tầng 2027")
    parser.add_argument("--top", type=int, default=25, help="Số lượng mã Top Rổ Vàng xuất ra")
    parser.add_argument("--out", type=str, default="output", help="Thư mục lưu kết quả")
    args = parser.parse_args()
    run_screen(top_n=args.top, out_dir=args.out)


if __name__ == "__main__":
    main()
