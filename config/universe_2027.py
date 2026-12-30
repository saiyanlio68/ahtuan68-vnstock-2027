"""
Cấu hình rổ cổ phiếu thanh khoản, phân loại ngành vĩ mô 2027 (bối cảnh thiếu vốn / lãi suất cao)
và trọng số chấm điểm 4 tầng (thang 100 điểm).
"""

# Trọng số 4 tầng (Tổng = 100 điểm)
LAYER_WEIGHTS = {
    "macro_sector": 20.0,     # Tầng 1: Ngành hưởng lợi / phòng thủ thiếu vốn 2027
    "smart_money": 35.0,      # Tầng 2: Dòng tiền lớn, RS vs VN-Index, khối ngoại, tránh đu đỉnh
    "quality_fortress": 25.0, # Tầng 3: Tài chính pháo đài (Net Cash, D/E thấp, ROE cao, định giá hợp lý)
    "cash_dividend": 20.0,    # Tầng 4: Cổ tức tiền mặt cao & đều đặn
}

# Ánh xạ nhóm ngành chuẩn (nhận diện theo bcEconomicSectorName / industryActivity / ticker override)
# Tier 1 (20đ): Hưởng lợi trực tiếp lãi suất cao hoặc phòng thủ dòng tiền cực mạnh, ít khát vốn
# Tier 2 (13đ): Chọn lọc đầu ngành (CASA cao / tự chủ vốn / thiết yếu / xuất khẩu ít đòn bẩy)
# Tier 3 (6đ): Trung tính, phụ thuộc chu kỳ
# Tier 4 (0đ): Nhạy cảm lãi suất / thâm dụng nợ cao (BĐS vay nợ, xây lắp...)

SECTOR_TIERS = {
    # Tier 1: Pháo đài tiền mặt & Hưởng lợi lãi suất cao 2027
    "Bảo hiểm": (1, 20.0, "Hưởng lợi trực tiếp từ mặt bằng lãi suất tiền gửi & TPCP cao"),
    "Điện": (1, 20.0, "Nhu cầu điện 2027 tăng mạnh, dòng tiền đều, cổ tức tiền mặt cao"),
    "Nước & Tiện ích": (1, 20.0, "Độc quyền tự nhiên, dòng tiền phòng thủ ổn định, ít khát vốn"),
    "Cảng biển & Logistics": (1, 19.0, "Thu phí bằng tiền mặt đều, nhiều mã Net Cash & cổ tức cao"),
    "BĐS Khu công nghiệp": (1, 18.0, "Quỹ đất sạch thu tiền thuê một lần, lượng tiền gửi lớn"),

    # Tier 2: Tự chủ vốn / Nắm nguồn vốn chọn lọc
    "Công nghệ & Viễn thông": (2, 15.0, "Biên lợi nhuận tốt, tài chính lành mạnh, ít phụ thuộc nợ vay"),
    "Dược phẩm & Y tế": (2, 15.0, "Phòng thủ thiết yếu, bảng cân đối rất sạch, cổ tức tiền mặt đều"),
    "Dầu khí & Hóa chất": (2, 14.0, "Nhiều DN đầu ngành có lượng tiền mặt ròng lớn & cổ tức cao"),
    "Ngân hàng (Chọn lọc)": (2, 13.0, "Nắm nguồn vốn; ưu tiên ngân hàng CASA cao, ROE tốt, ít nợ xấu BĐS"),
    "Tiêu dùng & Bán lẻ": (2, 12.0, "Dòng tiền bán hàng trực tiếp, ưu tiên DN ít vay nợ & cổ tức tốt"),
    "Vật liệu & SX Pháo đài": (2, 12.0, "DN sản xuất đầu ngành sạch nợ, nắm thị phần & dòng tiền mạnh"),

    # Tier 3: Chu kỳ / Xuất khẩu / Chứng khoán (chọn lọc kỹ theo dòng tiền & tài chính)
    "Xuất khẩu (Thủy sản/Dệt may/Gỗ)": (3, 8.0, "Hưởng lợi tỷ giá nhưng cần cảnh giác rủi ro thuế quan Mỹ"),
    "Chứng khoán": (3, 8.0, "Hưởng lợi nâng hạng & CCP 2027 nhưng biến động mạnh theo thanh khoản"),
    "Thép & Xây dựng": (3, 5.0, "Chu kỳ cao, nhạy cảm chi phí vốn"),

    # Tier 4: Nhạy cảm cao với môi trường thiếu vốn / lãi suất cao
    "BĐS Dân cư": (4, 0.0, "Nhạy cảm trực tiếp với chi phí vốn, lãi suất cao & áp lực trái phiếu"),
    "Khác": (3, 6.0, "Đánh giá trung tính, cần soi kỹ nền tảng riêng lẻ"),
}

# Rổ cổ phiếu đại diện toàn thị trường (HOSE, HNX, UPCOM có thanh khoản) phân nhóm rõ ràng
# để vừa đo chính xác dòng tiền ngành (Sector Rotation), vừa lọc ra Rổ Vàng 2027.
UNIVERSE_BY_SECTOR = {
    "Bảo hiểm": ["BVH", "BMI", "MIG", "BIC", "PVI", "PTI", "VNR", "PGI", "PRE", "ABI"],
    "Điện": ["NT2", "QTP", "PPC", "REE", "POW", "PC1", "VSH", "TMP", "SJD", "CHP", "BTP", "HND", "GEG"],
    "Nước & Tiện ích": ["BWE", "TDM", "DNP", "NTH"],
    "Cảng biển & Logistics": ["GMD", "HAH", "VSC", "PVT", "VTP", "SCS", "PHP", "DVP", "TCL", "VTO", "VIP", "CDN", "SGN", "ACV"],
    "BĐS Khu công nghiệp": ["IDC", "SZC", "PHR", "DPR", "SIP", "NTC", "LHG", "KBC", "BCM", "VGC", "D2D", "TIP"],
    "Công nghệ & Viễn thông": ["FPT", "CTR", "CMG", "VGI", "FOX", "ELC", "ITD"],
    "Dược phẩm & Y tế": ["DHG", "IMP", "TRA", "DBD", "DMC", "OPC", "TNH"],
    "Dầu khí & Hóa chất": ["GAS", "PVS", "PVD", "BSR", "PLX", "DGC", "DPM", "DCM", "CSV", "BFC", "LAS", "DDV", "PLC"],
    "Ngân hàng (Chọn lọc)": ["VCB", "MBB", "ACB", "CTG", "BID", "TCB", "VPB", "HDB", "STB", "TPB", "VIB", "LPB", "MSB", "OCB"],
    "Tiêu dùng & Bán lẻ": ["VNM", "SAB", "QNS", "MWG", "PNJ", "FRT", "DGW", "MSN", "KDC", "MCH", "TLG"],
    "Vật liệu & SX Pháo đài": ["BMP", "PTB", "RAL", "VLB", "DHA", "KSB", "DRC", "GVR", "HT1"],
    "Xuất khẩu (Thủy sản/Dệt may/Gỗ)": ["VHC", "ANV", "FMC", "TNG", "MSH", "STK", "VGT"],
    "Chứng khoán": ["SSI", "VCI", "HCM", "MBS", "VND", "SHS", "FTS", "BSI", "DSE"],
    "Thép & Xây dựng": ["HPG", "HSG", "NKG", "CTD", "VCG", "HHV", "CII"],
    "BĐS Dân cư": ["VHM", "KDH", "NLG", "NTL", "PDR", "DXG", "DIG", "VRE"],
}

# Ánh xạ ngược ticker -> sector
TICKER_TO_SECTOR = {
    ticker: sector
    for sector, tickers in UNIVERSE_BY_SECTOR.items()
    for ticker in tickers
}

ALL_UNIVERSE_TICKERS = list(TICKER_TO_SECTOR.keys())

# Ngưỡng lọc cứng (Hard Gates) cho Rổ Vàng (đảm bảo thanh khoản & không dính cổ phiếu yếu nền tảng)
HARD_GATES = {
    "min_avg_value_20d_vnd": 1_000_000_000,  # Thanh khoản tối thiểu 1.0 tỷ/phiên (phù hợp giai đoạn thanh khoản thấp 2026-2027)
    "min_roe_pct": 8.0,                      # ROE tối thiểu 8%
    "max_pe": 30.0,                          # Loại mã lỗ (P/E <= 0) hoặc định giá quá bong bóng (P/E > 30)
    "max_debt_to_equity_non_fin": 120.0,     # DN phi tài chính: Nợ vay / VCSH tối đa 120% (ưu tiên mạnh < 60% & Net Cash)
    "min_cash_div_yield_pct": 2.5,           # Có trả cổ tức tiền mặt thực tế (>= 2.5%; ưu tiên mạnh >= 6%)
}
