/* HydroLog frontend logic — plain JavaScript, no framework.
 * Talks to the Flask backend, renders the result card and the public map.
 */

const API_BASE = "http://localhost:5000";

const RISK = {
  clean:        { color: "#2e9e5b", label: "ЧИСТО" },
  moderate:     { color: "#e0a32e", label: "УМЕРЕННО" },
  contaminated: { color: "#d24b4b", label: "ЗАГРЯЗНЕНО" },
};
const STATUS_COLOR = { safe: "#2e9e5b", warning: "#e0a32e", danger: "#d24b4b" };

/* ---------- map ---------- */
const map = L.map("map").setView([51.13, 71.43], 6); // Kazakhstan
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  attribution: "© OpenStreetMap",
}).addTo(map);

function addMarker(lat, lon, risk, popupHtml) {
  if (lat == null || lon == null) return;
  L.circleMarker([lat, lon], {
    radius: 9,
    color: "#fff",
    weight: 2,
    fillColor: (RISK[risk] || RISK.moderate).color,
    fillOpacity: 0.9,
  }).addTo(map).bindPopup(popupHtml);
}

/* Load every existing submission so the map is never empty. */
async function loadSubmissions() {
  try {
    const rows = await (await fetch(`${API_BASE}/submissions`)).json();
    rows.forEach((r) => {
      addMarker(r.lat, r.lon, r.risk_level,
        `<b>Проба #${r.id}</b><br>Индекс: ${r.quality_index}/100<br>` +
        `pH ${r.ph} · TDS ${r.tds} · мутн. ${r.turbidity} NTU<br>` +
        `<small>${r.created_at}</small>`);
    });
  } catch (e) {
    console.warn("Бэкенд недоступен — карта показана без данных.", e);
  }
}
loadSubmissions();

/* ---------- BLE: simulate a reading from the HydroLog stick ----------
 * The real device streams pH/TDS/turbidity over Bluetooth Low Energy.
 * For the web MVP we simulate that handshake so the demo runs without
 * the physical hardware on the table.                                  */
document.getElementById("ble-btn").addEventListener("click", () => {
  const rnd = (a, b) => +(a + Math.random() * (b - a)).toFixed(1);
  document.getElementById("ph").value        = rnd(5.0, 8.6);
  document.getElementById("tds").value       = Math.round(rnd(120, 1300));
  document.getElementById("turbidity").value = rnd(0.3, 18);
  document.getElementById("lat").value = (51.0 + Math.random()).toFixed(4);
  document.getElementById("lon").value = (71.0 + Math.random()).toFixed(4);
  flash(document.getElementById("ble-btn"), "✓ Данные получены с устройства");
});

function flash(btn, text) {
  const old = btn.textContent;
  btn.textContent = text;
  setTimeout(() => (btn.textContent = old), 1500);
}

/* ---------- SVG quality gauge ---------- */
function gaugeSvg(index, color) {
  const r = 34, c = 2 * Math.PI * r;
  const filled = (index / 100) * c;
  return `
  <svg width="90" height="90" viewBox="0 0 90 90">
    <circle cx="45" cy="45" r="${r}" fill="none" stroke="#e6ecea" stroke-width="9"/>
    <circle cx="45" cy="45" r="${r}" fill="none" stroke="${color}"
            stroke-width="9" stroke-linecap="round"
            stroke-dasharray="${filled} ${c}" transform="rotate(-90 45 45)"/>
    <text x="45" y="50" text-anchor="middle" font-size="20"
          font-weight="700" fill="#16323d">${index}</text>
  </svg>`;
}

/* ---------- submit ---------- */
document.getElementById("reading-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const form = new FormData(ev.target);

  let data;
  try {
    const resp = await fetch(`${API_BASE}/upload`, { method: "POST", body: form });
    data = await resp.json();
    if (!resp.ok) throw new Error(data.error || "Ошибка сервера");
  } catch (e) {
    alert("Не удалось связаться с бэкендом HydroLog.\n" + e.message);
    return;
  }
  renderResult(data, form);
});

function renderResult(data, form) {
  const risk = RISK[data.risk_level] || RISK.moderate;
  const p = data.parameters;

  const paramRow = (name, label) => {
    const s = p[name];
    return `<div class="param" style="background:${STATUS_COLOR[s.status]}1a">
      <span><span class="dot" style="background:${STATUS_COLOR[s.status]}"></span>
        &nbsp;${label}</span>
      <b>${s.value}${s.unit ? " " + s.unit : ""}</b></div>`;
  };

  let photoHtml = "";
  if (data.photo_url) {
    photoHtml = `<img class="photo-preview" src="${API_BASE}${data.photo_url}" alt="проба"/>`;
  }

  document.getElementById("result-empty").style.display = "none";
  const body = document.getElementById("result-body");
  body.style.display = "block";
  body.innerHTML = `
    <div class="gauge-wrap">
      ${gaugeSvg(data.quality_index, risk.color)}
      <div>
        <span class="badge" style="background:${risk.color}">${risk.label}</span>
        <p style="margin:8px 0 0;font-size:12px;">Индекс качества воды</p>
        <p style="margin:2px 0 0;font-size:11px;color:#7a8f8f;">
          Достоверность скрининга: ${Math.round(data.confidence * 100)}%</p>
      </div>
    </div>
    ${paramRow("ph", "pH")}
    ${paramRow("tds", "TDS")}
    ${paramRow("turbidity", "Мутность")}
    <p style="font-size:12px;margin-top:10px;">
      <b>Косвенная нагрузка частицами:</b> ${data.particle_load}</p>
    <p style="font-size:12px;"><b>Вероятный источник:</b> ${data.suggested_source}</p>
    <p style="font-size:12px;"><b>Рекомендация:</b> ${data.recommendation}</p>
    ${photoHtml}
    <p class="muted">${data.disclaimer}</p>
  `;

  const lat = parseFloat(form.get("lat"));
  const lon = parseFloat(form.get("lon"));
  if (!Number.isNaN(lat) && !Number.isNaN(lon)) {
    addMarker(lat, lon, data.risk_level,
      `<b>Проба #${data.id}</b><br>Индекс: ${data.quality_index}/100`);
    map.setView([lat, lon], 9);
  }
}
