"""
Client chính thức cho DNSE LightSpeed API V2 (WebSocket Market Data Streaming).
Bám sát đặc tả kỹ thuật tại: https://developers.dnse.com.vn/docs/sdk/build_websocket/

Tính năng:
- Xác thực HMAC-SHA256 (api_key + timestamp + microsecond nonce)
- Tự động duy trì kết nối (echo PONG + chủ động gửi PING mỗi 25 giây)
- Tự động reconnect với exponential backoff (1s -> 60s), xử lý kết nối hết hạn 8 giờ
- Hỗ trợ subscribe đồng thời: tick.G1.json, tick_extra.G1.json, foreign.G1.json, market_index.VNINDEX.json
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import time
from typing import Awaitable, Callable

import websockets

logger = logging.getLogger(__name__)

DNSE_WS_URL = "wss://ws-openapi.dnse.com.vn/v1/stream?encoding=json"

CONTROL_ACTIONS = {
    "welcome",
    "auth_success",
    "subscribed",
    "unsubscribed",
    "ping",
    "pong",
    "connection_expired",
    "error",
}


def build_ws_auth_payload(
    api_key: str,
    api_secret: str,
    timestamp: int | None = None,
    nonce: str | None = None,
) -> dict:
    """Sinh auth message theo chuẩn HMAC-SHA256 của DNSE OpenAPI V2."""
    ts = timestamp if timestamp is not None else int(time.time())
    nc = nonce if nonce is not None else str(int(time.time() * 1_000_000))
    message = f"{api_key}:{ts}:{nc}"
    signature = hmac.new(
        api_secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return {
        "action": "auth",
        "api_key": api_key,
        "signature": signature,
        "timestamp": ts,
        "nonce": nc,
    }


class DnseWebSocketClient:
    """Async WebSocket client bền bỉ kết nối DNSE LightSpeed Market Data V2."""

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        symbols: list[str],
        on_data: Callable[[dict], Awaitable[None]],
        include_foreign: bool = True,
        include_vnindex: bool = True,
        ws_url: str = DNSE_WS_URL,
        heartbeat_interval: float = 25.0,
    ) -> None:
        self.api_key = api_key.strip()
        self.api_secret = api_secret.strip()
        self.symbols = sorted({s.strip().upper() for s in symbols if s.strip()})
        self.on_data = on_data
        self.include_foreign = include_foreign
        self.include_vnindex = include_vnindex
        self.ws_url = ws_url
        self.heartbeat_interval = heartbeat_interval
        self._stop_event = asyncio.Event()

    @classmethod
    def from_env(
        cls,
        symbols: list[str],
        on_data: Callable[[dict], Awaitable[None]],
        include_foreign: bool = True,
        include_vnindex: bool = True,
    ) -> "DnseWebSocketClient":
        api_key = os.getenv("DNSE_API_KEY", "").strip()
        api_secret = os.getenv("DNSE_API_SECRET", "").strip()
        if not api_key or not api_secret:
            raise ValueError(
                "Thiếu DNSE_API_KEY hoặc DNSE_API_SECRET trong biến môi trường / file .env.\n"
                "Hãy đăng ký LightSpeed API trên Entrade X (DNSE) rồi điền vào .env."
            )
        return cls(
            api_key=api_key,
            api_secret=api_secret,
            symbols=symbols,
            on_data=on_data,
            include_foreign=include_foreign,
            include_vnindex=include_vnindex,
        )

    def build_subscribe_payload(self) -> dict:
        channels: list[dict] = [
            {"name": "tick.G1.json", "symbols": self.symbols},
            {"name": "tick_extra.G1.json", "symbols": self.symbols},
        ]
        if self.include_foreign:
            channels.append({"name": "foreign.G1.json", "symbols": self.symbols})
        if self.include_vnindex:
            channels.append({"name": "market_index.VNINDEX.json", "symbols": []})
        return {"action": "subscribe", "channels": channels}

    def stop(self) -> None:
        self._stop_event.set()

    async def _heartbeat_loop(self, ws) -> None:
        """Chủ động gửi ping định kỳ 25s để tránh NAT/proxy ngắt kết nối nhàn rỗi."""
        while not self._stop_event.is_set():
            await asyncio.sleep(self.heartbeat_interval)
            try:
                await ws.send(json.dumps({"action": "ping"}))
            except Exception:
                break

    async def run_forever(self) -> None:
        backoff = 1.0
        while not self._stop_event.is_set():
            try:
                logger.info("Đang kết nối DNSE WebSocket (%d mã Rổ Vàng)...", len(self.symbols))
                async with websockets.connect(self.ws_url, ping_interval=None, max_size=2**22) as ws:
                    # 1. Nhận welcome message
                    welcome_raw = await asyncio.wait_for(ws.recv(), timeout=15)
                    welcome = json.loads(welcome_raw)
                    logger.info("DNSE Session: %s", welcome.get("session_id"))

                    # 2. Xác thực HMAC-SHA256 trong vòng 30s
                    auth_msg = build_ws_auth_payload(self.api_key, self.api_secret)
                    await ws.send(json.dumps(auth_msg))
                    auth_resp = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
                    if auth_resp.get("action") != "auth_success":
                        raise RuntimeError(f"DNSE auth thất bại: {auth_resp}")
                    logger.info("Xác thực DNSE thành công! Rate limit: %s", auth_resp.get("rate_limit"))

                    # 3. Subscribe các kênh dữ liệu thị trường
                    sub_payload = self.build_subscribe_payload()
                    await ws.send(json.dumps(sub_payload))
                    backoff = 1.0  # reset backoff sau khi kết nối ổn định

                    hb_task = asyncio.create_task(self._heartbeat_loop(ws))
                    try:
                        async for raw in ws:
                            if self._stop_event.is_set():
                                break
                            data = json.loads(raw)
                            action = data.get("action")
                            if action in CONTROL_ACTIONS:
                                if action == "ping":
                                    await ws.send(
                                        json.dumps({"action": "pong", "timestamp": data.get("timestamp")})
                                    )
                                elif action == "subscribed":
                                    logger.info("Đã subscribe thành công %d mã trên DNSE Market Data.", len(self.symbols))
                                elif action == "connection_expired":
                                    logger.info("Phiên DNSE đạt giới hạn 8 giờ — sẽ tự động reconnect ngay.")
                                    break
                                elif action == "error":
                                    logger.error("DNSE WS error [%s]: %s", data.get("code"), data.get("message"))
                            else:
                                await self.on_data(data)
                    finally:
                        hb_task.cancel()

            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("Mất kết nối DNSE WS (%s). Thử kết nối lại sau %.0fs...", exc, backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2.0, 60.0)
