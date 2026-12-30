"""
Bot săn Dòng tiền lớn Realtime trên DNSE LightSpeed API V2 dành riêng cho "Rổ Vàng 2027".

Nguyên lý an toàn 2 vòng:
- Vòng 1 (screener.py): Đã lọc cứng nền tảng Pháo đài + Ngành 2027 + Cổ tức tiền mặt cao -> lưu ở output/golden_basket_2027.json
- Vòng 2 (realtime_bot.py): Chỉ theo dõi đúng Rổ Vàng này trên DNSE WebSocket và bắn cảnh báo ngay khi:
    1. LỆNH CÁ MẬP (Large Active Buy): Có lệnh mua chủ động đơn lẻ >= ngưỡng (mặc định 500 triệu VND)
    2. GOM DỒN DẬP (Accumulation Burst): Trong 5 phút, tổng mua chủ động lớn >= 1.5 tỷ VND và tỷ lệ mua chủ động >= 65%
    3. KHỐI NGOẠI GOM MẠNH (Foreign Surge): Khối ngoại mua ròng đột biến trong phiên >= 5 tỷ VND

Cách chạy:
    # Chạy chế độ mô phỏng để test logic cảnh báo (không cần API key):
    python -m src.realtime_bot --simulate

    # Chạy realtime với DNSE LightSpeed API V2 (cần điền .env):
    python -m src.realtime_bot --basket output/golden_basket_2027.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from src.dnse_client import DnseWebSocketClient
from src.notifier import AlertNotifier

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


@dataclass
class AlertConfig:
    large_trade_vnd: float = 500_000_000.0      # Lệnh mua chủ động đơn lẻ >= 500 triệu
    burst_window_sec: int = 300                 # Cửa sổ 5 phút
    burst_buy_value_vnd: float = 1_500_000_000.0  # Tổng mua chủ động 5 phút >= 1.5 tỷ
    burst_buy_ratio: float = 0.65               # Tỷ lệ mua chủ động >= 65%
    foreign_net_surge_vnd: float = 5_000_000_000.0  # Khối ngoại mua ròng trong phiên >= 5 tỷ

    @classmethod
    def from_env(cls) -> "AlertConfig":
        return cls(
            large_trade_vnd=float(os.getenv("LARGE_TRADE_VND", "500000000")),
            burst_window_sec=int(os.getenv("BURST_WINDOW_SEC", "300")),
            burst_buy_value_vnd=float(os.getenv("BURST_BUY_VALUE_VND", "1500000000")),
            burst_buy_ratio=float(os.getenv("BURST_BUY_RATIO", "0.65")),
            foreign_net_surge_vnd=float(os.getenv("FOREIGN_NET_SURGE_VND", "5000000000")),
        )


class SmartMoneyDetector:
    """Bộ phát hiện dòng tiền lớn theo từng tick khớp lệnh từ DNSE WebSocket."""

    def __init__(
        self,
        stock_meta: dict[str, dict],
        config: AlertConfig,
        notifier: AlertNotifier,
    ) -> None:
        self.stock_meta = stock_meta
        self.config = config
        self.notifier = notifier
        # Lưu các lệnh khớp trong cửa sổ trượt: (timestamp, side, value_vnd, price)
        self._window: dict[str, deque[tuple[float, str, float, float]]] = defaultdict(deque)
        self._last_foreign_net: dict[str, float] = {}

    @staticmethod
    def _normalize_price_vnd(raw_price: float) -> float:
        """DNSE có thể trả giá theo nghìn đồng (VD: 45.25) hoặc đồng (45250)."""
        if raw_price <= 0:
            return 0.0
        return raw_price * 1000.0 if raw_price < 1000.0 else raw_price

    @staticmethod
    def _normalize_side(raw_side: str | None) -> str:
        s = str(raw_side or "").upper()
        if s in ("B", "BUY", "SIDE_BUY", "ACTIVE_BUY", "1"):
            return "BUY"
        if s in ("S", "SELL", "SIDE_SELL", "ACTIVE_SELL", "2"):
            return "SELL"
        return "UNKNOWN"

    def _meta_footer(self, symbol: str) -> str:
        m = self.stock_meta.get(symbol, {})
        if not m:
            return ""
        return (
            f"\n📊 <b>Hồ sơ Rổ Vàng 2027:</b> Điểm {m.get('total_score', '?')}/100 | "
            f"Ngành: {m.get('sector_vn', '?')}\n"
            f"🛡 ROE: {m.get('roe', '?')}% | P/E: {m.get('pe', '?')} | "
            f"NetDebt/VCSH: {m.get('net_debt_to_equity_pct', '?')}% | "
            f"Cổ tức TM: <b>{m.get('dividend_yield_pct', '?')}%</b>"
        )

    def process_message(self, data: dict, now: float | None = None) -> list[str]:
        """Xử lý 1 data message từ DNSE WS và trả về danh sách loại cảnh báo đã kích hoạt."""
        ts = now if now is not None else time.time()
        triggered: list[str] = []
        symbol = str(data.get("symbol") or "").upper()
        if not symbol or symbol not in self.stock_meta:
            return triggered

        # 1) Xử lý Foreign Investor stream (foreign.G1.json)
        if any(k in data for k in ("buyVal", "sellVal", "foreignBuyValue", "netBuyVal")):
            buy_val = float(data.get("buyVal") or data.get("foreignBuyValue") or 0.0)
            sell_val = float(data.get("sellVal") or data.get("foreignSellValue") or 0.0)
            net_val = float(data.get("netBuyVal") if data.get("netBuyVal") is not None else (buy_val - sell_val))
            prev_net = self._last_foreign_net.get(symbol, 0.0)
            self._last_foreign_net[symbol] = net_val

            if net_val >= self.config.foreign_net_surge_vnd and prev_net < self.config.foreign_net_surge_vnd:
                msg = (
                    f"🌍 <b>KHỐI NGOẠI GOM MẠNH — {symbol}</b>\n"
                    f"• Mua ròng trong phiên: <b>+{net_val/1e9:.2f} tỷ VND</b>"
                    f"{self._meta_footer(symbol)}"
                )
                self.notifier.send(symbol, "FOREIGN_SURGE", msg)
                triggered.append("FOREIGN_SURGE")
            return triggered

        # 2) Xử lý Trade / Trade Extra stream (tick.G1.json / tick_extra.G1.json)
        raw_price = float(data.get("matchPrice") or data.get("price") or 0.0)
        match_qtty = float(data.get("matchQtty") or data.get("matchVol") or data.get("volume") or 0.0)
        if raw_price <= 0 or match_qtty <= 0:
            return triggered

        price_vnd = self._normalize_price_vnd(raw_price)
        trade_val = price_vnd * match_qtty
        side = self._normalize_side(data.get("side") or data.get("orderSide") or data.get("matchSide"))

        # Cảnh báo 1: Lệnh cá mập mua chủ động đơn lẻ
        if side == "BUY" and trade_val >= self.config.large_trade_vnd:
            msg = (
                f"🐋 <b>LỆNH CÁ MẬP MUA CHỦ ĐỘNG — {symbol}</b>\n"
                f"• Giá khớp: <b>{price_vnd:,.0f} đ</b> | KL: <b>{match_qtty:,.0f} cp</b>\n"
                f"• Giá trị lệnh: <b>{trade_val/1e9:.2f} tỷ VND</b>"
                f"{self._meta_footer(symbol)}"
            )
            self.notifier.send(symbol, "LARGE_BUY", msg)
            triggered.append("LARGE_BUY")

        # Cập nhật cửa sổ trượt 5 phút
        q = self._window[symbol]
        q.append((ts, side, trade_val, price_vnd))
        cutoff = ts - self.config.burst_window_sec
        while q and q[0][0] < cutoff:
            q.popleft()

        buy_sum = sum(v for _, sd, v, _ in q if sd == "BUY")
        sell_sum = sum(v for _, sd, v, _ in q if sd == "SELL")
        known_sum = buy_sum + sell_sum
        if known_sum > 0:
            buy_ratio = buy_sum / known_sum
            if buy_sum >= self.config.burst_buy_value_vnd and buy_ratio >= self.config.burst_buy_ratio:
                msg = (
                    f"🚀 <b>DÒNG TIỀN GOM DỒN DẬP ({self.config.burst_window_sec//60}P) — {symbol}</b>\n"
                    f"• Giá hiện tại: <b>{price_vnd:,.0f} đ</b>\n"
                    f"• Tổng mua chủ động {self.config.burst_window_sec//60}p: <b>{buy_sum/1e9:.2f} tỷ VND</b> "
                    f"(Tỷ lệ mua chủ động: <b>{buy_ratio*100:.1f}%</b>)"
                    f"{self._meta_footer(symbol)}"
                )
                self.notifier.send(symbol, "ACCUMULATION_BURST", msg)
                triggered.append("ACCUMULATION_BURST")

        return triggered


def load_golden_basket(path: str) -> dict[str, dict]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(
            f"Không tìm thấy {path}. Hãy chạy `python -m src.screener` trước để tạo Rổ Vàng 2027."
        )
    payload = json.loads(p.read_text(encoding="utf-8"))
    return {item["ticker"].upper(): item for item in payload.get("golden_basket", [])}


async def run_simulation(basket_path: str) -> None:
    """Chạy mô phỏng luồng sự kiện DNSE để kiểm thử bộ cảnh báo mà không cần API Key."""
    stock_meta = load_golden_basket(basket_path)
    sample_tickers = list(stock_meta.keys())[:3]
    notifier = AlertNotifier.from_env()
    detector = SmartMoneyDetector(stock_meta=stock_meta, config=AlertConfig.from_env(), notifier=notifier)

    logger.info("=== CHẾ ĐỘ MÔ PHỎNG DNSE REALTIME (%s) ===", ", ".join(sample_tickers))
    t0 = time.time()
    tk1 = sample_tickers[0]
    p1 = stock_meta[tk1]["price_close"]

    # 1. Lệnh cá mập 600 triệu
    qty1 = int(650_000_000 / max(p1, 1000))
    detector.process_message({"symbol": tk1, "matchPrice": p1, "matchQtty": qty1, "side": "BUY"}, now=t0)

    # 2. Chuỗi gom dồn dập > 1.5 tỷ trong 5 phút
    for i in range(1, 5):
        detector.process_message({"symbol": tk1, "matchPrice": p1 * 1.005, "matchQtty": int(350_000_000 / max(p1, 1000)), "side": "BUY"}, now=t0 + i * 20)

    # 3. Khối ngoại mua ròng > 5 tỷ
    if len(sample_tickers) > 1:
        tk2 = sample_tickers[1]
        detector.process_message({"symbol": tk2, "buyVal": 9_200_000_000, "sellVal": 2_800_000_000}, now=t0 + 90)
    logger.info("=== KẾT THÚC MÔ PHỎNG ===")


async def run_live(basket_path: str) -> None:
    stock_meta = load_golden_basket(basket_path)
    symbols = list(stock_meta.keys())
    notifier = AlertNotifier.from_env()
    detector = SmartMoneyDetector(stock_meta=stock_meta, config=AlertConfig.from_env(), notifier=notifier)

    async def on_data(msg: dict) -> None:
        detector.process_message(msg)

    client = DnseWebSocketClient.from_env(symbols=symbols, on_data=on_data)
    await client.run_forever()


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Bot cảnh báo dòng tiền lớn Realtime qua DNSE LightSpeed API V2")
    parser.add_argument("--basket", default="output/golden_basket_2027.json", help="Đường dẫn file Rổ Vàng JSON")
    parser.add_argument("--simulate", action="store_true", help="Chạy mô phỏng không cần DNSE API Key")
    args = parser.parse_args()

    if args.simulate:
        asyncio.run(run_simulation(args.basket))
    else:
        asyncio.run(run_live(args.basket))


if __name__ == "__main__":
    main()
