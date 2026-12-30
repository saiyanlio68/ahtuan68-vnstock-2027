# VNStock 2027 — App Lọc Cổ Phiếu & Dòng Tiền Lớn (Created by AhTuan68)

📱 **Mở trực tiếp ứng dụng Mobile PWA tại:**  
👉 **[https://saiyanlio68.github.io/ahtuan68-vnstock-2027/](https://saiyanlio68.github.io/ahtuan68-vnstock-2027/)**

---

## 📲 Cài như App trên điện thoại (mở 1 chạm, toàn màn hình)

- **iPhone (Safari):** Mở đường link trên bằng **Safari** → bấm biểu tượng **Chia sẻ (⬆️)** → chọn **"Thêm vào MH chính" (Add to Home Screen)** → bấm **Thêm**.
- **Android (Chrome):** Mở đường link trên bằng **Chrome** → bấm nút **"Cài App"** ở đầu trang (hoặc menu `⋮` → **Cài đặt ứng dụng**).

## ⚡ Tự động cập nhật hàng ngày (GitHub Actions)

- Hệ thống tự động quét 145 mã cổ phiếu Việt Nam theo công thức **4 Tầng 2027** lúc **11:35** (chốt phiên sáng) và **15:15** (sau ATC, Thứ 2 – Thứ 6, giờ Việt Nam) và cập nhật thẳng vào ứng dụng.
- Bất kỳ lúc nào muốn quét thủ công, chỉ cần vào tab **Actions → Daily VNStock 2027 Auto-Scan → Run workflow**.

## 📐 Bộ lọc 4 Tầng 2027 (Thang 100 điểm)

1. **Tầng 1 — Ngành vĩ mô 2027 (20đ):** Ưu tiên ngành phòng thủ & hưởng lợi nền lãi suất cao (Bảo hiểm, Điện, Nước, Cảng biển – Logistics, KCN quỹ đất sạch, Công nghệ, Dược, Dầu khí/Hóa chất Net Cash, Ngân hàng chọn lọc); loại nhóm BĐS vay nợ cao.
2. **Tầng 2 — Dòng tiền lớn & RS (35đ):** Sức mạnh tương đối RS 20D/60D so với VN-Index, đột biến thanh khoản 5D/20D, dòng tiền khối ngoại 5D/20D, lọc tránh đu đỉnh.
3. **Tầng 3 — Tài chính Pháo đài (25đ):** Ưu tiên doanh nghiệp **Net Cash** (Tiền & tiền gửi > Tổng nợ vay), ROE cao, P/E & P/B an toàn để lỡ sai nhịp vẫn yên tâm nắm giữ.
4. **Tầng 4 — Cổ tức tiền mặt (20đ):** Ưu tiên cổ tức tiền mặt cao (5%–10%+) & chi trả đều đặn.

## 🐋 Bonus: Bot Săn Dòng Tiền Lớn Realtime với DNSE LightSpeed API V2

Nếu bạn muốn nhận cảnh báo **lệnh cá mập realtime từng giây** về Telegram/Discord bằng tài khoản **DNSE** của mình:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # Điền DNSE_API_KEY, DNSE_API_SECRET, TELEGRAM_BOT_TOKEN
python -m src.screener --top 30
python -m src.realtime_bot --basket output/golden_basket_2027.json
```

---
*Created by AhTuan68*
