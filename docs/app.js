/* AhTuan68 VNStock 2027 PWA — Created by AhTuan68 */

const STATE = {
  data: null,
  activeTab: "golden",
  quickFilter: "all",
  sector: "",
  sortBy: "total_score",
  search: "",
  allSearch: "",
  watchlist: new Set(JSON.parse(localStorage.getItem("at68_watchlist") || "[]")),
  deferredInstallPrompt: null,
};

const $ = (id) => document.getElementById(id);

function fmtNum(v, d = 1) {
  if (v === null || v === undefined || v === "") return "—";
  return Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
}

function fmtSigned(v, d = 1, suffix = "") {
  if (v === null || v === undefined || v === "") return "—";
  const n = Number(v);
  return `${n > 0 ? "+" : ""}${n.toFixed(d)}${suffix}`;
}

function saveWatchlist() {
  localStorage.setItem("at68_watchlist", JSON.stringify([...STATE.watchlist]));
}

function toggleWatchlist(ticker, ev) {
  if (ev) ev.stopPropagation();
  if (STATE.watchlist.has(ticker)) {
    STATE.watchlist.delete(ticker);
  } else {
    STATE.watchlist.add(ticker);
  }
  saveWatchlist();
  renderCurrentTab();
  // Update button inside open modal if visible
  const modalBtn = document.querySelector("[data-modal-star]");
  if (modalBtn && modalBtn.dataset.modalStar === ticker) {
    const starred = STATE.watchlist.has(ticker);
    modalBtn.textContent = starred ? "★ Đang theo dõi" : "☆ Theo dõi";
  }
}

function signalBadge(tag, passed = true) {
  if (!passed) return `<span class="badge badge-red">Loại lọc cứng</span>`;
  const t = String(tag || "");
  if (t.includes("DÒNG TIỀN VÀO MẠNH")) return `<span class="badge badge-green">🔥 Dòng tiền mạnh</span>`;
  if (t.includes("PHÁO ĐÀI")) return `<span class="badge badge-blue">🛡 Pháo đài tích lũy</span>`;
  if (t.includes("GIỮ NHỊP")) return `<span class="badge badge-gold">⚡ Giữ nhịp tốt</span>`;
  if (t.includes("THEO DÕI")) return `<span class="badge badge-red">⚠️ Chờ chỉnh</span>`;
  return `<span class="badge badge-muted">💎 Vùng gom giá trị</span>`;
}

function stockCardHTML(s, rank = null) {
  const starred = STATE.watchlist.has(s.ticker);
  const rsCls = (s.rs_20d_vs_vni ?? 0) >= 0 ? "text-green" : "text-red";
  const fnCls = (s.foreign_net_5d_bn ?? 0) > 0 ? "text-green" : ((s.foreign_net_5d_bn ?? 0) < 0 ? "text-red" : "text-muted");
  const nde = s.net_debt_to_equity_pct;
  const ndeCls = nde !== null && nde < 0 ? "text-green" : "text-gold";
  const divCls = (s.dividend_yield_pct ?? 0) >= 6 ? "text-green" : "";

  return `
    <article class="stock-card" onclick="openDetail('${s.ticker}')">
      <div class="card-top">
        <div style="min-width:0">
          <div class="ticker-line">
            ${rank !== null ? `<span class="rank-pill">#${rank}</span>` : ""}
            <span class="ticker-code">${s.ticker}</span>
            <span class="rank-pill">${s.exchange || ""}</span>
          </div>
          <div class="sector-meta">${s.sector_vn} • ${s.company_name}</div>
        </div>
        <div class="price-col">
          <div>
            <div class="price-val tabular">${fmtNum(s.price_close, 0)}</div>
            <span class="score-pill tabular">${fmtNum(s.total_score, 1)} đ</span>
          </div>
          <button class="star-btn ${starred ? "starred" : ""}" onclick="toggleWatchlist('${s.ticker}', event)" aria-label="Theo dõi">
            ${starred ? "★" : "☆"}
          </button>
        </div>
      </div>

      <div class="stack-bar" title="T1:${s.score_macro} | T2:${s.score_smart_money} | T3:${s.score_fortress} | T4:${s.score_dividend}">
        <div style="width:${s.score_macro || 0}%;background:var(--c1)"></div>
        <div style="width:${s.score_smart_money || 0}%;background:var(--c2)"></div>
        <div style="width:${s.score_fortress || 0}%;background:var(--c3)"></div>
        <div style="width:${s.score_dividend || 0}%;background:var(--c4)"></div>
      </div>

      <div class="metrics-grid tabular">
        <div class="m-box">
          <div class="m-lbl">RS 20D</div>
          <div class="m-val ${rsCls}">${fmtSigned(s.rs_20d_vs_vni, 1, "%")}</div>
        </div>
        <div class="m-box">
          <div class="m-lbl">Ngoại 5D</div>
          <div class="m-val ${fnCls}">${fmtSigned(s.foreign_net_5d_bn, 1, "t")}</div>
        </div>
        <div class="m-box">
          <div class="m-lbl">Nợ ròng/VCSH</div>
          <div class="m-val ${ndeCls}">${nde === null ? "—" : fmtSigned(nde, 0, "%")}</div>
        </div>
        <div class="m-box">
          <div class="m-lbl">Cổ tức TM</div>
          <div class="m-val ${divCls}">${fmtNum(s.dividend_yield_pct, 1)}%</div>
        </div>
      </div>

      <div class="card-foot">
        ${signalBadge(s.signal_tag, s.passed_hard_gates !== false)}
        <span class="text-muted tabular">ROE ${fmtNum(s.roe, 1)}% • PE ${fmtNum(s.pe, 1)}x</span>
      </div>
    </article>
  `;
}

function renderKPIs() {
  const { vnindex, stats, updated_at_vn } = STATE.data;
  $("headerMeta").innerHTML = `
    <span class="tabular">VNI <b>${fmtNum(vnindex.close, 2)}</b> (<span class="${vnindex.ret_1d >= 0 ? "text-green" : "text-red"}">${fmtSigned(vnindex.ret_1d, 2, "%")}</span>)</span>
    <span>• ${updated_at_vn.replace(" (GMT+7)", "")}</span>
  `;
  $("kpiVni").textContent = fmtNum(vnindex.close, 2);
  $("kpiVniSub").innerHTML = `20D: <span class="${vnindex.ret_20d >= 0 ? "text-green" : "text-red"}">${fmtSigned(vnindex.ret_20d, 2, "%")}</span>`;
  $("kpiGolden").textContent = `${stats.golden_count} mã`;
  $("kpiGoldenSub").textContent = `Trên ${stats.universe_valid} mã toàn sàn`;
  $("kpiStrong").textContent = `${stats.strong_flow_count} mã`;
  $("kpiDiv").textContent = `${stats.high_div_count} mã`;
  $("kpiNetCash").textContent = `Net Cash: ${stats.net_cash_count} mã`;
  $("settingsUpdated").textContent = updated_at_vn;
}

function renderGolden() {
  let rows = [...STATE.data.golden_stocks];
  const q = STATE.search.trim().toLowerCase();

  if (q) {
    rows = rows.filter(
      (s) => s.ticker.toLowerCase().includes(q) || String(s.company_name || "").toLowerCase().includes(q)
    );
  }
  if (STATE.sector) {
    rows = rows.filter((s) => s.sector_vn === STATE.sector);
  }
  if (STATE.quickFilter === "strong") {
    rows = rows.filter((s) => String(s.signal_tag || "").includes("DÒNG TIỀN VÀO MẠNH"));
  } else if (STATE.quickFilter === "fortress") {
    rows = rows.filter((s) => String(s.signal_tag || "").includes("PHÁO ĐÀI") || (s.score_fortress || 0) >= 22);
  } else if (STATE.quickFilter === "highdiv") {
    rows = rows.filter((s) => (s.dividend_yield_pct || 0) >= 7.0);
  } else if (STATE.quickFilter === "netcash") {
    rows = rows.filter((s) => s.net_debt_to_equity_pct !== null && s.net_debt_to_equity_pct < 0);
  } else if (STATE.quickFilter === "foreign") {
    rows = rows.filter((s) => (s.foreign_net_5d_bn || 0) > 0);
  }

  const key = STATE.sortBy;
  const asc = key === "net_debt_to_equity_pct" || key === "pe";
  rows.sort((a, b) => {
    const va = a[key] ?? (asc ? 99999 : -99999);
    const vb = b[key] ?? (asc ? 99999 : -99999);
    return asc ? va - vb : vb - va;
  });

  if (!rows.length) {
    $("goldenList").innerHTML = `<div class="empty-state">Không có mã nào khớp bộ lọc hiện tại. Hãy thử chọn "Tất cả".</div>`;
    return;
  }
  $("goldenList").innerHTML = rows.map((s, i) => stockCardHTML(s, i + 1)).join("");
}

function renderSectors() {
  const sectors = STATE.data.sectors;
  const maxAbs = Math.max(...sectors.map((s) => Math.abs(s["RS_20D_TB_%"] || 0)), 10);

  $("sectorList").innerHTML = sectors
    .map((sec) => {
      const rs = Number(sec["RS_20D_TB_%"] || 0);
      const fn = Number(sec["Khối_ngoại_5D_tỷ"] || 0);
      const pct = Math.min(100, (Math.abs(rs) / maxAbs) * 100);
      const color = rs >= 0 ? "var(--green)" : "var(--red)";
      return `
        <div class="sector-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
            <div>
              <span style="font-weight:800;font-size:14.5px">${sec["Ngành"]}</span>
              <span class="rank-pill" style="margin-left:5px">Tier ${sec["Tier_2027"]}</span>
            </div>
            <span class="tabular ${rs >= 0 ? "text-green" : "text-red"}" style="font-weight:800;font-size:14px">
              RS ${fmtSigned(rs, 2, "%")}
            </span>
          </div>
          <div class="rs-track">
            <div class="rs-fill" style="width:${pct}%;background:${color}"></div>
          </div>
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:6px;font-size:12px" class="tabular">
            <span>Đạt Rổ Vàng: <b>${sec["Số_mã_đạt_Rổ_Vàng"]}/${sec["Số_mã_quét"]}</b></span>
            <span class="${fn >= 0 ? "text-green" : "text-red"}">Ngoại 5D: <b>${fmtSigned(fn, 1, " tỷ")}</b></span>
            <span>Cổ tức TB: <b>${fmtNum(sec["Cổ_tức_TM_TB_%"], 1)}%</b></span>
          </div>
          <div style="font-size:12px;margin-top:6px;color:var(--muted)">
            Dẫn dắt RS: <b style="color:var(--primary)">${sec["Mã_dẫn_dắt_RS"]}</b> — ${sec["Luận_điểm_2027"]}
          </div>
        </div>
      `;
    })
    .join("");
}

function renderWatchlist() {
  const allByTicker = new Map(STATE.data.all_stocks.map((s) => [s.ticker, s]));
  const items = [...STATE.watchlist].map((t) => allByTicker.get(t)).filter(Boolean);

  if (!items.length) {
    $("watchlistContainer").innerHTML = `
      <div class="empty-state">
        Chưa có mã nào trong Danh mục theo dõi.<br/>
        Bấm biểu tượng <b>☆</b> ở tab Rổ Vàng hoặc ô tra cứu bên dưới để lưu mã yêu thích.
      </div>`;
  } else {
    $("watchlistContainer").innerHTML = items.map((s) => stockCardHTML(s)).join("");
  }

  const q = STATE.allSearch.trim().toLowerCase();
  if (!q) {
    $("allSearchResults").innerHTML = "";
    return;
  }
  const matches = STATE.data.all_stocks
    .filter((s) => s.ticker.toLowerCase().includes(q) || String(s.company_name || "").toLowerCase().includes(q))
    .slice(0, 12);

  if (!matches.length) {
    $("allSearchResults").innerHTML = `<div class="empty-state">Không tìm thấy mã "${STATE.allSearch}" trong 145 mã đang theo dõi.</div>`;
    return;
  }
  $("allSearchResults").innerHTML = matches.map((s) => stockCardHTML(s)).join("");
}

function openDetail(ticker) {
  const s = STATE.data.all_stocks.find((x) => x.ticker === ticker);
  if (!s) return;
  const starred = STATE.watchlist.has(s.ticker);
  const netCashTxt =
    s.net_debt_to_equity_pct !== null && s.net_debt_to_equity_pct < 0
      ? `<span class="text-green">Net Cash ${fmtNum(s.net_cash_bn, 0)} tỷ (${s.net_debt_to_equity_pct}%)</span>`
      : `<span class="text-gold">Nợ ròng/VCSH: ${fmtSigned(s.net_debt_to_equity_pct, 1, "%")}</span>`;

  const layerBar = (label, val, max, color) => `
    <div class="layer-row">
      <div class="layer-head tabular">
        <span>${label}</span>
        <b>${fmtNum(val, 1)} / ${max}</b>
      </div>
      <div class="rs-track" style="height:7px;margin:0">
        <div class="rs-fill" style="width:${Math.min(100, (val / max) * 100)}%;background:${color}"></div>
      </div>
    </div>
  `;

  $("detailSheet").innerHTML = `
    <div class="sheet-handle"></div>
    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;margin-bottom:10px">
      <div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <span style="font-size:22px;font-weight:900;color:var(--primary)">${s.ticker}</span>
          <span class="rank-pill">${s.exchange}</span>
          <span class="score-pill tabular">${fmtNum(s.total_score, 1)} / 100 đ</span>
        </div>
        <div style="font-size:13px;font-weight:600;margin-top:3px">${s.company_name}</div>
        <div style="font-size:12px;color:var(--muted);margin-top:2px">
          ${s.sector_vn} (Tier ${s.sector_tier}) • BCTC ${s.report_period || "Q3/2026"}
        </div>
      </div>
      <button onclick="closeDetail()" class="icon-btn">✕</button>
    </div>

    <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:12px">
      ${signalBadge(s.signal_tag, s.passed_hard_gates !== false)}
      <button data-modal-star="${s.ticker}" onclick="toggleWatchlist('${s.ticker}')" class="icon-btn">
        ${starred ? "★ Đang theo dõi" : "☆ Theo dõi"}
      </button>
    </div>

    ${s.passed_hard_gates === false ? `<div class="badge badge-red" style="display:block;border-radius:10px;padding:8px 10px;margin-bottom:10px">⚠️ Lý do loại lọc cứng: ${s.gate_notes}</div>` : ""}

    <div class="settings-card" style="padding:11px 12px;margin-bottom:10px">
      ${layerBar("Tầng 1 — Ngành vĩ mô 2027", s.score_macro, 20, "var(--c1)")}
      ${layerBar("Tầng 2 — Dòng tiền lớn & RS", s.score_smart_money, 35, "var(--c2)")}
      ${layerBar("Tầng 3 — Pháo đài Tài chính", s.score_fortress, 25, "var(--c3)")}
      ${layerBar("Tầng 4 — Cổ tức Tiền mặt", s.score_dividend, 20, "var(--c4)")}
    </div>

    <div class="detail-grid tabular">
      <div class="detail-box">
        <div class="kpi-label">Giá đóng cửa & GTGD 20D</div>
        <div style="font-size:15px;font-weight:800;margin-top:2px">${fmtNum(s.price_close, 0)} đ</div>
        <div class="kpi-sub">TB 20D: ${fmtNum(s.avg_val_20d_bn, 1)} tỷ/phiên</div>
      </div>
      <div class="detail-box">
        <div class="kpi-label">Sức mạnh RS & RSI(14)</div>
        <div style="font-size:15px;font-weight:800;margin-top:2px" class="${s.rs_20d_vs_vni >= 0 ? "text-green" : "text-red"}">
          RS 20D: ${fmtSigned(s.rs_20d_vs_vni, 2, "%")}
        </div>
        <div class="kpi-sub">RSI: ${fmtNum(s.rsi_14, 1)} • Vol 5D/20D: ${fmtNum(s.vol_ratio_5d, 2)}x</div>
      </div>
      <div class="detail-box">
        <div class="kpi-label">Khối ngoại mua/bán ròng</div>
        <div style="font-size:14px;font-weight:800;margin-top:2px" class="${s.foreign_net_5d_bn >= 0 ? "text-green" : "text-red"}">
          5D: ${fmtSigned(s.foreign_net_5d_bn, 1, " tỷ")}
        </div>
        <div class="kpi-sub">20D: ${fmtSigned(s.foreign_net_20d_bn, 1, " tỷ")}</div>
      </div>
      <div class="detail-box">
        <div class="kpi-label">Cổ tức Tiền mặt</div>
        <div style="font-size:15px;font-weight:800;margin-top:2px" class="text-green">${fmtNum(s.dividend_yield_pct, 2)}%</div>
        <div class="kpi-sub">Độ đều đặn: ${s.dividend_point || 0}/5 ⭐</div>
      </div>
      <div class="detail-box" style="grid-column: span 2">
        <div class="kpi-label">Pháo đài Tài chính (BCTC ${s.report_period || "Q3/2026"})</div>
        <div style="font-size:13.5px;font-weight:700;margin-top:3px">${netCashTxt}</div>
        <div class="kpi-sub" style="margin-top:3px">
          ROE: <b>${fmtNum(s.roe, 1)}%</b> • P/E: <b>${fmtNum(s.pe, 2)}x</b> • P/B: <b>${fmtNum(s.pb, 2)}x</b> • Nợ vay/VCSH: <b>${fmtNum(s.debt_to_equity_pct, 1)}%</b>
        </div>
      </div>
    </div>

    <div class="action-row">
      <a class="btn-link btn-primary" href="https://fireant.vn/ma-chung-khoan/${s.ticker}" target="_blank" rel="noopener">📈 Xem FireAnt</a>
      <a class="btn-link btn-outline" href="https://www.dnse.com.vn/senses/co-phieu-${s.ticker}" target="_blank" rel="noopener">⚡ Xem DNSE</a>
    </div>
    <div style="text-align:center;font-size:11px;color:var(--muted);margin-top:12px">Created by AhTuan68</div>
  `;
  $("detailModal").classList.remove("hidden");
}

function closeDetail() {
  $("detailModal").classList.add("hidden");
}

function renderCurrentTab() {
  if (!STATE.data) return;
  if (STATE.activeTab === "golden") renderGolden();
  else if (STATE.activeTab === "sectors") renderSectors();
  else if (STATE.activeTab === "watchlist") renderWatchlist();
}

function switchTab(tab) {
  STATE.activeTab = tab;
  ["golden", "sectors", "watchlist", "settings"].forEach((t) => {
    $(`tab-${t}`).classList.toggle("hidden", t !== tab);
  });
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tab);
  });
  window.scrollTo({ top: 0, behavior: "smooth" });
  renderCurrentTab();
}

async function loadData(bustCache = false) {
  const btn = $("refreshBtn");
  btn.textContent = "⏳";
  try {
    const url = bustCache ? `data/latest.json?t=${Date.now()}` : "data/latest.json";
    const res = await fetch(url, { cache: bustCache ? "no-store" : "default" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    STATE.data = await res.json();

    // Populate sector select once
    const sel = $("sectorSelect");
    if (sel.options.length <= 1) {
      [...new Set(STATE.data.golden_stocks.map((s) => s.sector_vn))].sort().forEach((sec) => {
        const opt = document.createElement("option");
        opt.value = sec;
        opt.textContent = sec;
        sel.appendChild(opt);
      });
    }

    renderKPIs();
    renderCurrentTab();
  } catch (err) {
    $("goldenList").innerHTML = `<div class="empty-state">Không tải được dữ liệu (${err.message}). Bấm 🔄 để thử lại.</div>`;
  } finally {
    btn.textContent = "🔄";
  }
}

function setupInstallBanner() {
  const isStandalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  if (isStandalone) return;

  const isIOS = /iphone|ipad|ipod/i.test(navigator.userAgent);
  const banner = $("installBanner");
  const btn = $("installBtn");
  const hint = $("installHint");

  if (isIOS) {
    banner.classList.remove("hidden");
    hint.textContent = 'Safari: bấm nút Chia sẻ (⬆️) → chọn "Thêm vào MH chính" để dùng như App.';
    btn.textContent = "Xem hướng dẫn";
    btn.onclick = () => switchTab("settings");
  }

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    STATE.deferredInstallPrompt = e;
    banner.classList.remove("hidden");
    hint.textContent = "Cài biểu tượng AhTuan68 ra màn hình chính, mở 1 chạm không cần trình duyệt.";
    btn.textContent = "Cài App";
    btn.onclick = async () => {
      if (!STATE.deferredInstallPrompt) return;
      STATE.deferredInstallPrompt.prompt();
      await STATE.deferredInstallPrompt.userChoice;
      STATE.deferredInstallPrompt = null;
      banner.classList.add("hidden");
    };
  });
}

function setupTheme() {
  const saved = localStorage.getItem("at68_theme");
  if (saved === "light") document.documentElement.classList.add("light");
  const updateIcon = () => {
    $("themeBtn").textContent = document.documentElement.classList.contains("light") ? "🌙" : "☀️";
  };
  updateIcon();
  $("themeBtn").addEventListener("click", () => {
    document.documentElement.classList.toggle("light");
    localStorage.setItem("at68_theme", document.documentElement.classList.contains("light") ? "light" : "dark");
    updateIcon();
  });
}

function init() {
  setupTheme();
  setupInstallBanner();

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  }

  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  $("refreshBtn").addEventListener("click", () => loadData(true));
  $("searchInput").addEventListener("input", (e) => {
    STATE.search = e.target.value;
    renderGolden();
  });
  $("allSearchInput").addEventListener("input", (e) => {
    STATE.allSearch = e.target.value;
    renderWatchlist();
  });
  $("sectorSelect").addEventListener("change", (e) => {
    STATE.sector = e.target.value;
    renderGolden();
  });
  $("sortSelect").addEventListener("change", (e) => {
    STATE.sortBy = e.target.value;
    renderGolden();
  });

  document.querySelectorAll("#quickChips .chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll("#quickChips .chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      STATE.quickFilter = chip.dataset.filter;
      renderGolden();
    });
  });

  $("detailModal").addEventListener("click", (e) => {
    if (e.target === $("detailModal")) closeDetail();
  });

  loadData(false);
}

window.openDetail = openDetail;
window.closeDetail = closeDetail;
window.toggleWatchlist = toggleWatchlist;

document.addEventListener("DOMContentLoaded", init);
