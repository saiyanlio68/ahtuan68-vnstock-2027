"""
Module xuất kết quả Bộ lọc 4 Tầng 2027 sang Google Sheets qua gsheets CLI.
Tối ưu số lượng request (dùng raw-batch + batch + retry khi gặp 429) để tránh giới hạn quota.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
import time
from pathlib import Path

import pandas as pd

GSHEETS_BIN = "gsheets"


def _run_gsheets(*args: str, retries: int = 4) -> str:
    cmd = [GSHEETS_BIN, *args]
    delay = 5.0
    for attempt in range(retries):
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            return res.stdout.strip()
        err = res.stderr + res.stdout
        if "429" in err or "RATE_LIMIT_EXCEEDED" in err:
            if attempt < retries - 1:
                time.sleep(delay)
                delay = min(delay * 2, 25.0)
                continue
        raise RuntimeError(f"gsheets failed ({res.returncode}): {err[:400]}")
    raise RuntimeError("gsheets retries exhausted")


def _clean_cell(v):
    if pd.isna(v):
        return ""
    if isinstance(v, float):
        return round(v, 2)
    return v


def _rgb(hex_color: str) -> dict:
    h = hex_color.lstrip("#")
    return {
        "red": int(h[0:2], 16) / 255.0,
        "green": int(h[2:4], 16) / 255.0,
        "blue": int(h[4:6], 16) / 255.0,
    }


def export_to_google_sheet(spreadsheet_id: str, out_dir: str = "output") -> None:
    out_path = Path(out_dir)
    golden_df = pd.read_csv(out_path / "golden_basket_2027.csv")
    sector_df = pd.read_csv(out_path / "sector_flow_2027.csv")
    all_df = pd.read_csv(out_path / "all_scored_2027.csv")
    meta = json.loads((out_path / "golden_basket_2027.json").read_text(encoding="utf-8"))

    # 1. Setup tabs via 1 single raw-batch (zero read requests needed on a fresh spreadsheet)
    # Use fixed deterministic sheetIds: 0 (existing default), 101 (Dong_Tien_Nganh), 102 (Toan_Thi_Truong)
    setup_requests = [
        {
            "updateSheetProperties": {
                "properties": {"sheetId": 0, "title": "Ro_Vang_2027", "gridProperties": {"frozenRowCount": 2, "frozenColumnCount": 1}},
                "fields": "title,gridProperties.frozenRowCount,gridProperties.frozenColumnCount",
            }
        },
        {
            "addSheet": {
                "properties": {"sheetId": 101, "title": "Dong_Tien_Nganh", "gridProperties": {"frozenRowCount": 1, "frozenColumnCount": 1}}
            }
        },
        {
            "addSheet": {
                "properties": {"sheetId": 102, "title": "Toan_Thi_Truong", "gridProperties": {"frozenRowCount": 1, "frozenColumnCount": 1}}
            }
        },
    ]
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump({"requests": setup_requests}, f, ensure_ascii=False)
        setup_file = f.name
    try:
        _run_gsheets("mutate", "raw-batch", spreadsheet_id, "-f", setup_file)
    except RuntimeError as exc:
        if "already exists" not in str(exc):
            raise

    # 2. Build all 3 tables & write in 1 single batch call
    vni = meta["vnindex"]
    banner = [
        [
            f"BỘ LỌC CỔ PHIẾU VIỆT NAM 2027 — RỔ VÀNG ({len(golden_df)} MÃ ĐẠT CHUẨN)",
            f"Cập nhật: {meta['generated_at']}",
            f"VN-Index ({vni['last_date']}): {vni['close']} (20D: {vni['ret_20d']:+.2f}%)",
        ]
    ]
    g_cols = [
        ("ticker", "Mã CP"),
        ("exchange", "Sàn"),
        ("sector_vn", "Nhóm ngành 2027"),
        ("sector_tier", "Tier"),
        ("price_close", "Giá đóng cửa"),
        ("total_score", "Tổng điểm /100"),
        ("score_macro", "T1: Ngành /20"),
        ("score_smart_money", "T2: Dòng tiền /35"),
        ("score_fortress", "T3: Pháo đài /25"),
        ("score_dividend", "T4: Cổ tức /20"),
        ("rs_20d_vs_vni", "RS 20D vs VNI (%)"),
        ("vol_ratio_5d", "Vol 5D/20D (x)"),
        ("foreign_net_5d_bn", "Ngoại 5D (tỷ)"),
        ("foreign_net_20d_bn", "Ngoại 20D (tỷ)"),
        ("rsi_14", "RSI(14)"),
        ("roe", "ROE (%)"),
        ("pe", "P/E"),
        ("pb", "P/B"),
        ("net_debt_to_equity_pct", "Nợ ròng/VCSH (%)"),
        ("net_cash_bn", "Tiền mặt ròng (tỷ)"),
        ("dividend_yield_pct", "Cổ tức TM (%)"),
        ("avg_val_20d_bn", "GTGD TB 20D (tỷ)"),
        ("signal_tag", "Tín hiệu hành động"),
        ("company_name", "Tên doanh nghiệp"),
    ]
    g_rows = [[lbl for _, lbl in g_cols]] + [
        [_clean_cell(row.get(c, "")) for c, _ in g_cols] for _, row in golden_df.iterrows()
    ]

    s_headers = [
        "Nhóm ngành", "Tier 2027", "Số mã quét", "Đạt Rổ Vàng",
        "RS 20D TB (%)", "RS 60D TB (%)", "Vol 5D/20D (x)",
        "Ngoại 5D (tỷ)", "Ngoại 20D (tỷ)", "Cổ tức TM TB (%)",
        "Điểm TB /100", "Top mã dẫn dắt RS", "Luận điểm vĩ mô 2027",
    ]
    s_cols = [
        "Ngành", "Tier_2027", "Số_mã_quét", "Số_mã_đạt_Rổ_Vàng",
        "RS_20D_TB_%", "RS_60D_TB_%", "Vol_5D_vs_20D",
        "Khối_ngoại_5D_tỷ", "Khối_ngoại_20D_tỷ", "Cổ_tức_TM_TB_%",
        "Điểm_TB_4_Tầng", "Mã_dẫn_dắt_RS", "Luận_điểm_2027",
    ]
    s_rows = [s_headers] + [[_clean_cell(row.get(c, "")) for c in s_cols] for _, row in sector_df.iterrows()]

    a_cols = [
        ("ticker", "Mã CP"),
        ("sector_vn", "Nhóm ngành"),
        ("price_close", "Giá"),
        ("total_score", "Tổng điểm"),
        ("passed_hard_gates", "Đạt Rổ Vàng"),
        ("rs_20d_vs_vni", "RS 20D (%)"),
        ("foreign_net_5d_bn", "Ngoại 5D (tỷ)"),
        ("roe", "ROE (%)"),
        ("pe", "P/E"),
        ("net_debt_to_equity_pct", "Nợ ròng/VCSH (%)"),
        ("dividend_yield_pct", "Cổ tức TM (%)"),
        ("avg_val_20d_bn", "GTGD 20D (tỷ)"),
        ("gate_notes", "Ghi chú lọc cứng"),
    ]
    a_rows = [[lbl for _, lbl in a_cols]] + [
        [_clean_cell(row.get(c, "")) for c, _ in a_cols] for _, row in all_df.iterrows()
    ]

    batch_ops = [
        {"op": "write", "range": "Ro_Vang_2027!A1", "data": banner},
        {"op": "write", "range": "Ro_Vang_2027!A2", "data": g_rows},
        {"op": "write", "range": "Dong_Tien_Nganh!A1", "data": s_rows},
        {"op": "write", "range": "Toan_Thi_Truong!A1", "data": a_rows},
    ]
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(batch_ops, f, ensure_ascii=False)
        batch_file = f.name
    _run_gsheets("mutate", "batch", spreadsheet_id, "-f", batch_file)

    # 3. Format all 3 tabs + autoResize in 1 single raw-batch call
    def _header_fmt(sheet_id: int, r0: int, r1: int, cols: int, bg: str, fg: str, center: bool = True) -> dict:
        fmt = {
            "backgroundColor": _rgb(bg),
            "textFormat": {"bold": True, "foregroundColor": _rgb(fg)},
        }
        if center:
            fmt["horizontalAlignment"] = "CENTER"
        return {
            "repeatCell": {
                "range": {"sheetId": sheet_id, "startRowIndex": r0, "endRowIndex": r1, "startColumnIndex": 0, "endColumnIndex": cols},
                "cell": {"userEnteredFormat": fmt},
                "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment)",
            }
        }

    def _autosize(sheet_id: int, cols: int) -> dict:
        return {
            "autoResizeDimensions": {
                "dimensions": {"sheetId": sheet_id, "dimension": "COLUMNS", "startIndex": 0, "endIndex": cols}
            }
        }

    fmt_requests = [
        _header_fmt(0, 0, 1, len(g_cols), "#0F172A", "#F8FAFC", center=False),
        _header_fmt(0, 1, 2, len(g_cols), "#1E3A8A", "#FFFFFF", center=True),
        _autosize(0, len(g_cols)),
        _header_fmt(101, 0, 1, len(s_cols), "#065F46", "#FFFFFF", center=True),
        _autosize(101, len(s_cols)),
        _header_fmt(102, 0, 1, len(a_cols), "#334155", "#FFFFFF", center=True),
        _autosize(102, len(a_cols)),
    ]
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump({"requests": fmt_requests}, f, ensure_ascii=False)
        fmt_file = f.name
    _run_gsheets("mutate", "raw-batch", spreadsheet_id, "-f", fmt_file)

    print(f"Đã xuất thành công lên Google Sheets: https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit")


def main() -> None:
    parser = argparse.ArgumentParser(description="Xuất kết quả Bộ lọc 2027 sang Google Sheets")
    parser.add_argument("--spreadsheet-id", required=True, help="Google Spreadsheet ID")
    parser.add_argument("--out", default="output", help="Thư mục output chứa CSV/JSON")
    args = parser.parse_args()
    export_to_google_sheet(args.spreadsheet_id, args.out)


if __name__ == "__main__":
    main()
