"""
Unit tests cho Bộ lọc 4 Tầng 2027, DNSE HMAC-SHA256 Auth, và SmartMoneyDetector.
Chạy: pytest hoặc python -m unittest tests/test_screener.py
"""

import hashlib
import hmac
import unittest

from src.data_fetcher import StockRawData
from src.dnse_client import build_ws_auth_payload
from src.notifier import AlertNotifier
from src.realtime_bot import AlertConfig, SmartMoneyDetector
from src.scorer import score_stock


class TestScreener2027(unittest.TestCase):
    def setUp(self) -> None:
        self.vni = {"close": 1571.66, "ret_1d": -0.5, "ret_5d": -1.2, "ret_20d": -4.0, "ret_60d": -8.0}

    def test_net_cash_high_dividend_tier1_scores_high(self) -> None:
        raw = StockRawData(
            ticker="NT2",
            sector_vn="Điện",
            exchange="HOSE",
            company_name="Nhiệt điện Nhơn Trạch 2",
            industry_group="MANUFACTURING",
            price_close=22400.0,
            market_cap_bn=6450.0,
            pe=6.5,
            pb=1.2,
            roe=22.0,
            roa=14.0,
            dividend_yield_pct=8.5,
            dividend_point=5,
            financial_health_point=5,
            debt_to_equity_pct=20.0,
            net_debt_to_equity_pct=-55.0,
            net_cash_bn=2500.0,
            cash_ratio=1.1,
            pct_chg_20d=6.0,
            pct_chg_60d=12.0,
            avg_val_20d_bn=18.0,
            vol_ratio_1d_vs_20d=1.6,
            vol_ratio_5d_vs_20d=1.4,
            dist_ma20_pct=3.5,
            above_ma20=True,
            above_ma50=True,
            rsi_14=58.0,
            foreign_net_5d_bn=25.0,
            foreign_net_20d_bn=60.0,
        )
        scored = score_stock(raw, self.vni)
        self.assertTrue(scored.passed_hard_gates)
        self.assertGreaterEqual(scored.total_score, 80.0)
        self.assertEqual(scored.score_macro, 20.0)
        self.assertGreaterEqual(scored.score_fortress, 22.0)
        self.assertEqual(scored.score_dividend, 20.0)
        self.assertEqual(scored.signal_tag, "DÒNG TIỀN VÀO MẠNH")

    def test_high_debt_realestate_fails_hard_gates(self) -> None:
        raw = StockRawData(
            ticker="DEMO_RE",
            sector_vn="BĐS Dân cư",
            exchange="HOSE",
            industry_group="MANUFACTURING",
            price_close=15000.0,
            pe=25.0,
            pb=1.5,
            roe=6.0,
            dividend_yield_pct=0.0,
            debt_to_equity_pct=180.0,
            net_debt_to_equity_pct=150.0,
            avg_val_20d_bn=50.0,
        )
        scored = score_stock(raw, self.vni)
        self.assertFalse(scored.passed_hard_gates)
        self.assertEqual(scored.score_macro, 0.0)
        self.assertIn("Nợ/VCSH cao", scored.gate_notes)
        self.assertIn("Ngành nhạy cảm lãi suất cao", scored.gate_notes)

    def test_dnse_ws_hmac_signature(self) -> None:
        payload = build_ws_auth_payload(
            api_key="key123",
            api_secret="sec456",
            timestamp=1750000000,
            nonce="1750000000123456",
        )
        expected = hmac.new(
            b"sec456",
            b"key123:1750000000:1750000000123456",
            hashlib.sha256,
        ).hexdigest()
        self.assertEqual(payload["action"], "auth")
        self.assertEqual(payload["signature"], expected)

    def test_smart_money_detector_triggers_alerts_with_cooldown(self) -> None:
        meta = {
            "VNM": {
                "ticker": "VNM",
                "total_score": 81.0,
                "sector_vn": "Tiêu dùng & Bán lẻ",
                "roe": 30.0,
                "pe": 10.1,
                "net_debt_to_equity_pct": -47.2,
                "dividend_yield_pct": 10.66,
            }
        }
        notifier = AlertNotifier(cooldown_seconds=300)
        detector = SmartMoneyDetector(stock_meta=meta, config=AlertConfig(), notifier=notifier)

        # Single 600M active buy triggers LARGE_BUY
        res1 = detector.process_message({"symbol": "VNM", "matchPrice": 55.1, "matchQtty": 11000, "side": "BUY"}, now=1000.0)
        self.assertIn("LARGE_BUY", res1)

        # Additional buys pushing 5-min active buy >= 1.5B trigger ACCUMULATION_BURST
        res2 = detector.process_message({"symbol": "VNM", "matchPrice": 55.2, "matchQtty": 20000, "side": "BUY"}, now=1020.0)
        self.assertIn("ACCUMULATION_BURST", res2)

        # Foreign net surge >= 5B triggers FOREIGN_SURGE
        res3 = detector.process_message({"symbol": "VNM", "buyVal": 8_000_000_000, "sellVal": 1_500_000_000}, now=1050.0)
        self.assertIn("FOREIGN_SURGE", res3)

        # Non-golden-basket ticker is ignored
        res4 = detector.process_message({"symbol": "UNKNOWN", "matchPrice": 20.0, "matchQtty": 100000, "side": "BUY"}, now=1060.0)
        self.assertEqual(res4, [])


if __name__ == "__main__":
    unittest.main()
