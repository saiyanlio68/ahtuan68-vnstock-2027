"""
Engine chấm điểm 4 Tầng (Thang 100 điểm) cho bối cảnh Việt Nam 2027 (thiếu vốn / lãi suất cao):
  1. Tầng 1 — Vĩ mô & Ngành 2027 (20đ)
  2. Tầng 2 — Dòng tiền lớn & Sức mạnh tương đối RS (35đ)
  3. Tầng 3 — Nền tảng Tài chính Pháo đài (25đ) — lỡ sai nhịp vẫn yên tâm nắm giữ
  4. Tầng 4 — Cổ tức tiền mặt cao & đều đặn (20đ)
"""

from __future__ import annotations

from dataclasses import dataclass
import pandas as pd

from config.universe_2027 import HARD_GATES, SECTOR_TIERS
from src.data_fetcher import StockRawData


@dataclass
class ScoredStock:
    ticker: str
    company_name: str
    exchange: str
    sector_vn: str
    sector_tier: int
    price_close: float
    market_cap_bn: float
    avg_val_20d_bn: float

    # 4-layer scores
    score_macro: float
    score_smart_money: float
    score_fortress: float
    score_dividend: float
    total_score: float

    # Key metrics for display
    rs_20d_vs_vni: float
    rs_60d_vs_vni: float
    pct_chg_20d: float
    vol_ratio_5d: float
    rsi_14: float
    dist_ma20_pct: float
    foreign_net_5d_bn: float
    foreign_net_20d_bn: float

    roe: float | None
    pe: float | None
    pb: float | None
    debt_to_equity_pct: float | None
    net_debt_to_equity_pct: float | None
    net_cash_bn: float | None
    cash_ratio: float | None
    financial_health_point: int

    dividend_yield_pct: float
    dividend_point: int

    passed_hard_gates: bool
    gate_notes: str
    signal_tag: str
    report_period: str
    last_trade_date: str


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def score_stock(raw: StockRawData, vni_bench: dict[str, float]) -> ScoredStock:
    # ---------------------------------------------------------
    # TẦNG 1: Vĩ mô & Ngành 2027 (Tối đa 20 điểm)
    # ---------------------------------------------------------
    tier, base_macro, _ = SECTOR_TIERS.get(raw.sector_vn, (3, 6.0, ""))
    score_macro = base_macro

    # ---------------------------------------------------------
    # TẦNG 2: Dòng tiền lớn & Sức mạnh tương đối (Tối đa 35 điểm)
    # ---------------------------------------------------------
    rs_20d = raw.pct_chg_20d - vni_bench["ret_20d"]
    rs_60d = raw.pct_chg_60d - vni_bench["ret_60d"]

    # 2a. RS 20 phiên & 60 phiên so với VN-Index (tối đa 14đ)
    # RS > 0 là khỏe hơn thị trường chung; RS >= +12% đạt trần
    s_rs20 = _clamp((rs_20d + 4.0) / 16.0, 0.0, 1.0) * 8.0
    s_rs60 = _clamp((rs_60d + 6.0) / 24.0, 0.0, 1.0) * 6.0

    # 2b. Dòng tiền / Thanh khoản gia tăng (tối đa 9đ)
    # Ưu tiên vol TB 5 phiên tăng trên TB 20 phiên (dòng tiền gom đều) hoặc nổ vol 1 phiên
    vol_boost = max(raw.vol_ratio_5d_vs_20d, 0.85 * raw.vol_ratio_1d_vs_20d)
    s_vol = _clamp((vol_boost - 0.75) / 0.85, 0.0, 1.0) * 6.0
    # Thanh khoản tuyệt đối đủ lớn cho tiền lớn đi vào (>= 10 tỷ/phiên thưởng thêm)
    s_liq = _clamp(raw.avg_val_20d_bn / 25.0, 0.0, 1.0) * 3.0

    # 2c. Dòng tiền khối ngoại (tối đa 6đ)
    s_foreign = 0.0
    if raw.foreign_net_5d_bn > 0:
        s_foreign += min(3.5, 1.5 + raw.foreign_net_5d_bn / 20.0)
    elif raw.foreign_net_5d_bn < -15.0:
        s_foreign -= 1.0
    if raw.foreign_net_20d_bn > 0:
        s_foreign += min(2.5, 1.0 + raw.foreign_net_20d_bn / 50.0)
    s_foreign = _clamp(s_foreign, 0.0, 6.0)

    # 2d. Xu hướng & An toàn điểm mua (tối đa 6đ — phạt nếu quá nóng/đu đỉnh)
    s_trend = 0.0
    if raw.above_ma20:
        s_trend += 2.5
    if raw.above_ma50:
        s_trend += 2.0
    if 42.0 <= raw.rsi_14 <= 66.0 and -3.0 <= raw.dist_ma20_pct <= 7.0:
        s_trend += 1.5  # Vùng nền/tích lũy đẹp, chưa bị kéo rướn
    elif raw.rsi_14 > 75.0 or raw.dist_ma20_pct > 13.0:
        s_trend -= 2.5  # Phạt đu đỉnh ngắn hạn

    score_smart_money = round(_clamp(s_rs20 + s_rs60 + s_vol + s_liq + s_foreign + s_trend, 0.0, 35.0), 2)

    # ---------------------------------------------------------
    # TẦNG 3: Nền tảng Tài chính Pháo đài (Tối đa 25 điểm)
    # ---------------------------------------------------------
    is_financial = raw.industry_group in ("BANK", "INSURANCE", "SECURITIES") or raw.sector_vn in (
        "Ngân hàng (Chọn lọc)",
        "Bảo hiểm",
        "Chứng khoán",
    )

    # 3a. Tự chủ vốn & Net Cash (tối đa 9đ)
    s_balance = 0.0
    if raw.sector_vn == "Ngân hàng (Chọn lọc)":
        # Với ngân hàng: đánh giá qua ROA, ROE, và financialHealthPoint
        roa_val = raw.roa or 0.0
        s_balance += _clamp((roa_val - 0.8) / 1.4, 0.0, 1.0) * 5.0
        s_balance += _clamp(raw.financial_health_point / 5.0, 0.0, 1.0) * 4.0
    else:
        nde = raw.net_debt_to_equity_pct
        de = raw.debt_to_equity_pct
        # Thưởng rất cao nếu Net Cash (net_debt_to_equity_pct < 0)
        if nde is not None:
            if nde <= -30.0:
                s_balance += 6.0  # Siêu pháo đài tiền mặt
            elif nde < 0.0:
                s_balance += 4.5 + _clamp((-nde) / 30.0, 0.0, 1.0) * 1.5
            elif nde <= 30.0:
                s_balance += 3.0
            elif nde <= 60.0:
                s_balance += 1.5
        elif de is not None and de <= 40.0:
            s_balance += 3.0

        # Kiểm tra thêm nợ vay gộp & khả năng thanh toán tiền mặt
        if de is not None and de <= 45.0:
            s_balance += 1.5
        if (raw.cash_ratio or 0.0) >= 0.5:
            s_balance += 1.5
        elif (raw.quick_ratio or 0.0) >= 1.2:
            s_balance += 1.0

    # 3b. Chất lượng sinh lời ROE & Sức khỏe dòng tiền (tối đa 9đ)
    roe_val = raw.roe or 0.0
    s_roe = _clamp((roe_val - 8.0) / 14.0, 0.0, 1.0) * 5.5
    s_health = _clamp(raw.financial_health_point / 5.0, 0.0, 1.0) * 3.5

    # 3c. Định giá an toàn P/E & P/B (tối đa 7đ — lỡ kẹp vẫn khó giảm sâu)
    s_val = 0.0
    if raw.pe is not None and raw.pe > 0:
        if raw.pe <= 9.0:
            s_val += 4.5
        elif raw.pe <= 13.0:
            s_val += 3.5
        elif raw.pe <= 18.0:
            s_val += 2.0
        elif raw.pe <= 24.0:
            s_val += 0.8
    if raw.pb is not None and raw.pb > 0:
        if raw.pb <= 1.3:
            s_val += 2.5
        elif raw.pb <= 2.2:
            s_val += 1.8
        elif raw.pb <= 3.2:
            s_val += 0.8

    score_fortress = round(_clamp(s_balance + s_roe + s_health + s_val, 0.0, 25.0), 2)

    # ---------------------------------------------------------
    # TẦNG 4: Cổ tức tiền mặt cao & đều đặn (Tối đa 20 điểm)
    # ---------------------------------------------------------
    dy = max(0.0, raw.dividend_yield_pct)
    # 0% -> 0đ, 5% -> 8.5đ, 8%+ -> 14đ (cap ở 14% tránh bẫy cổ tức bất thường 1 lần)
    effective_dy = min(dy, 14.0)
    if effective_dy >= 8.0:
        s_dy = 14.0
    elif effective_dy >= 5.0:
        s_dy = 9.0 + ((effective_dy - 5.0) / 3.0) * 5.0
    else:
        s_dy = (effective_dy / 5.0) * 9.0

    # Độ đều đặn chi trả (dividend_point 1..5 -> tối đa 6đ)
    s_div_consistency = _clamp(raw.dividend_point / 5.0, 0.0, 1.0) * 6.0
    score_dividend = round(_clamp(s_dy + s_div_consistency, 0.0, 20.0), 2)

    total_score = round(score_macro + score_smart_money + score_fortress + score_dividend, 2)

    # ---------------------------------------------------------
    # KIỂM TRA LỌC CỨNG (HARD GATES) CHO RỔ VÀNG 2027
    # ---------------------------------------------------------
    fails: list[str] = []
    if raw.avg_val_20d_bn * 1e9 < HARD_GATES["min_avg_value_20d_vnd"]:
        fails.append(f"Thanh khoản thấp ({raw.avg_val_20d_bn:.1f}tỷ)")
    if (raw.roe or 0.0) < HARD_GATES["min_roe_pct"]:
        fails.append(f"ROE thấp ({roe_val:.1f}%)")
    if raw.pe is None or raw.pe <= 0 or raw.pe > HARD_GATES["max_pe"]:
        fails.append(f"P/E không đạt ({raw.pe})")
    if not is_financial and raw.debt_to_equity_pct is not None:
        if raw.debt_to_equity_pct > HARD_GATES["max_debt_to_equity_non_fin"]:
            fails.append(f"Nợ/VCSH cao ({raw.debt_to_equity_pct:.0f}%)")
    if dy < HARD_GATES["min_cash_div_yield_pct"]:
        fails.append(f"Cổ tức TM thấp ({dy:.1f}%)")
    if tier == 4:
        fails.append("Ngành nhạy cảm lãi suất cao")

    passed = len(fails) == 0

    # Gắn nhãn tín hiệu hành động dễ đọc
    if not passed:
        signal = "LOẠI (Chưa đạt lọc cứng)"
    elif raw.rsi_14 > 74 or raw.dist_ma20_pct > 12:
        signal = "THEO DÕI (Đã kéo rướn, chờ chỉnh)"
    elif rs_20d > 3.0 and (raw.vol_ratio_5d_vs_20d >= 1.1 or raw.foreign_net_5d_bn > 5.0) and raw.above_ma20:
        signal = "DÒNG TIỀN VÀO MẠNH"
    elif (raw.net_debt_to_equity_pct is not None and raw.net_debt_to_equity_pct < -15) and dy >= 6.0 and raw.above_ma50:
        signal = "PHÁO ĐÀI TÍCH LŨY ĐẸP"
    elif raw.above_ma20:
        signal = "GIỮ NHỊP TỐT"
    else:
        signal = "VÙNG GOM GIÁ TRỊ (Chờ dòng tiền)"

    return ScoredStock(
        ticker=raw.ticker,
        company_name=raw.company_name,
        exchange=raw.exchange,
        sector_vn=raw.sector_vn,
        sector_tier=tier,
        price_close=raw.price_close,
        market_cap_bn=round(raw.market_cap_bn, 1),
        avg_val_20d_bn=round(raw.avg_val_20d_bn, 2),
        score_macro=score_macro,
        score_smart_money=score_smart_money,
        score_fortress=score_fortress,
        score_dividend=score_dividend,
        total_score=total_score,
        rs_20d_vs_vni=round(rs_20d, 2),
        rs_60d_vs_vni=round(rs_60d, 2),
        pct_chg_20d=round(raw.pct_chg_20d, 2),
        vol_ratio_5d=round(raw.vol_ratio_5d_vs_20d, 2),
        rsi_14=round(raw.rsi_14, 1),
        dist_ma20_pct=round(raw.dist_ma20_pct, 2),
        foreign_net_5d_bn=round(raw.foreign_net_5d_bn, 2),
        foreign_net_20d_bn=round(raw.foreign_net_20d_bn, 2),
        roe=round(raw.roe, 2) if raw.roe is not None else None,
        pe=round(raw.pe, 2) if raw.pe is not None else None,
        pb=round(raw.pb, 2) if raw.pb is not None else None,
        debt_to_equity_pct=round(raw.debt_to_equity_pct, 1) if raw.debt_to_equity_pct is not None else None,
        net_debt_to_equity_pct=round(raw.net_debt_to_equity_pct, 1) if raw.net_debt_to_equity_pct is not None else None,
        net_cash_bn=round(raw.net_cash_bn, 1) if raw.net_cash_bn is not None else None,
        cash_ratio=round(raw.cash_ratio, 2) if raw.cash_ratio is not None else None,
        financial_health_point=raw.financial_health_point,
        dividend_yield_pct=round(dy, 2),
        dividend_point=raw.dividend_point,
        passed_hard_gates=passed,
        gate_notes="; ".join(fails) if fails else "Đạt chuẩn Rổ Vàng",
        signal_tag=signal,
        report_period=raw.report_period,
        last_trade_date=raw.last_trade_date,
    )


def summarize_sector_flow(scored_list: list[ScoredStock]) -> pd.DataFrame:
    """Tổng hợp dòng tiền lớn & sức mạnh tương đối theo nhóm ngành."""
    df = pd.DataFrame([s.__dict__ for s in scored_list])
    rows = []
    for sector, grp in df.groupby("sector_vn"):
        tier, macro_pts, thesis = SECTOR_TIERS.get(sector, (3, 6.0, ""))
        top_leaders = (
            grp.sort_values("rs_20d_vs_vni", ascending=False)["ticker"].head(3).tolist()
        )
        rows.append(
            {
                "Ngành": sector,
                "Tier_2027": tier,
                "Số_mã_quét": len(grp),
                "Số_mã_đạt_Rổ_Vàng": int(grp["passed_hard_gates"].sum()),
                "RS_20D_TB_%": round(float(grp["rs_20d_vs_vni"].mean()), 2),
                "RS_60D_TB_%": round(float(grp["rs_60d_vs_vni"].mean()), 2),
                "Vol_5D_vs_20D": round(float(grp["vol_ratio_5d"].mean()), 2),
                "Khối_ngoại_5D_tỷ": round(float(grp["foreign_net_5d_bn"].sum()), 1),
                "Khối_ngoại_20D_tỷ": round(float(grp["foreign_net_20d_bn"].sum()), 1),
                "Cổ_tức_TM_TB_%": round(float(grp["dividend_yield_pct"].mean()), 2),
                "Điểm_TB_4_Tầng": round(float(grp["total_score"].mean()), 1),
                "Mã_dẫn_dắt_RS": ", ".join(top_leaders),
                "Luận_điểm_2027": thesis,
            }
        )
    out = pd.DataFrame(rows).sort_values(["RS_20D_TB_%", "Khối_ngoại_5D_tỷ"], ascending=[False, False]).reset_index(drop=True)
    return out
