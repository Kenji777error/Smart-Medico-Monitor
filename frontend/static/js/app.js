// =============================================================
// app.js â€” Mess Food Optimisation Tracker
// Vanilla JS, Fetch API, Chart.js
// =============================================================

// ---- Chart instances (kept so we can destroy before redraw) ----
const charts = {};

// ---- Colour helpers ----
function wastePctColor(pct) {
  if (pct === null || pct === undefined) return '#6c757d';
  if (pct < 20) return '#198754';   // green
  if (pct < 30) return '#fd7e14';   // amber
  return '#dc3545';                  // red
}

function statusBadge(pct) {
  if (pct === null || pct === undefined) return '<span class="badge badge-neutral">N/A</span>';
  if (pct < 20) return `<span class="badge badge-good"><i class="bi bi-check"></i> Good ${pct}%</span>`;
  if (pct < 30) return `<span class="badge badge-watch"><i class="bi bi-exclamation"></i> Watch ${pct}%</span>`;
  return `<span class="badge badge-bad"><i class="bi bi-x"></i> High ${pct}%</span>`;
}

function fmt(val, decimals = 2) {
  if (val === null || val === undefined) return 'n/a';
  return Number(val).toFixed(decimals);
}

// ---- Generic fetch wrapper ----
async function api(url, options = {}) {
  const res = await fetch(url, options);
  const json = await res.json();
  if (!res.ok) throw new Error(json.error || 'API error');
  return json;
}

// ---- Export chart as PNG ----
function exportChartPng(chartId, filename) {
  const chart = charts[chartId];
  if (!chart) return;
  const a = document.createElement('a');
  a.href = chart.toBase64Image();
  a.download = filename + '.png';
  a.click();
}

// ---- Destroy chart if exists ----
function destroyChart(id) {
  if (charts[id]) { charts[id].destroy(); delete charts[id]; }
}

// =============================================================
// SPA NAVIGATION
// =============================================================
let currentPage = 'dashboard';

function showPage(page) {
  document.querySelectorAll('.page-section').forEach(s => s.classList.remove('active'));
  document.querySelectorAll('[data-page]').forEach(l => l.classList.remove('active'));
  const section = document.getElementById('page-' + page);
  if (section) section.classList.add('active');
  document.querySelectorAll(`[data-page="${page}"]`).forEach(l => l.classList.add('active'));
  currentPage = page;
  // Load data for the page
  const loaders = {
    'dashboard':    loadDashboard,
    'trends':       loadTrends,
    'meals':        loadMeals,
    'dish-insights':loadDishInsights,
    'alerts':       loadAlerts,
    'settings':     loadSettings,
    'upload':       loadBatchHistory,
  };
  if (loaders[page]) loaders[page]();
}

document.querySelectorAll('[data-page]').forEach(link => {
  link.addEventListener('click', e => {
    e.preventDefault();
    showPage(link.dataset.page);
  });
});

// =============================================================
// DATE HELPERS â€” default to last 30 days
// =============================================================
function defaultDates() {
  const to   = new Date();
  const from = new Date();
  from.setDate(from.getDate() - 29);
  return {
    from: from.toISOString().slice(0, 10),
    to:   to.toISOString().slice(0, 10)
  };
}

function initDateInputs(fromId, toId) {
  const { from, to } = defaultDates();
  const f = document.getElementById(fromId);
  const t = document.getElementById(toId);
  if (f && !f.value) f.value = from;
  if (t && !t.value) t.value = to;
}

// ---- Populate meal-type dropdowns ----
async function populateMealTypeDropdowns() {
  try {
    const types = await api('/api/meal-types');
    const selects = ['db-meal-type','tr-meal-type','ml-meal-type','am-meal-type'];
    selects.forEach(id => {
      const sel = document.getElementById(id);
      if (!sel) return;
      // Keep first option (All / Select...)
      const first = sel.options[0];
      sel.innerHTML = '';
      sel.appendChild(first);
      types.forEach(t => {
        const opt = new Option(t.name, t.name);
        sel.appendChild(opt);
      });
    });
  } catch (e) { console.warn('Could not load meal types', e); }
}

// =============================================================
// DASHBOARD
// =============================================================
let autoRefreshTimer = null;

async function loadDashboard() {
  initDateInputs('db-from', 'db-to');
  const from      = document.getElementById('db-from').value;
  const to        = document.getElementById('db-to').value;
  const mealType  = document.getElementById('db-meal-type').value;

  let url = `/api/dashboard/summary?from=${from}&to=${to}`;
  if (mealType) url += `&meal_type=${encodeURIComponent(mealType)}`;

  try {
    const data = await api(url);
    const s = data.summary;

    // KPI cards
    document.getElementById('kpi-served').textContent = fmt(s.total_served_kg, 1) + ' kg';
    document.getElementById('kpi-waste').textContent  = fmt(s.total_waste_kg, 1) + ' kg';

    const pctEl = document.getElementById('kpi-pct');
    pctEl.textContent = s.waste_pct !== null ? fmt(s.waste_pct, 1) + '%' : 'n/a';
    pctEl.style.color = wastePctColor(s.waste_pct);

    document.getElementById('kpi-events').textContent = s.total_events || 'n/a';
    document.getElementById('kpi-gpd').textContent    = s.waste_per_event_g !== null ? fmt(s.waste_per_event_g, 1) + ' g' : 'n/a';

    // Trend
    const trendEl    = document.getElementById('kpi-trend');
    const trendLabel = document.getElementById('kpi-trend-label');
    if (s.trend) {
      const arrow = s.trend.direction === 'up' ? 'â–²' : 'â–¼';
      const cls   = s.trend.direction === 'up' ? 'trend-up' : 'trend-down';
      trendEl.innerHTML = `<span class="${cls}">${arrow} ${s.trend.pct_change}%</span>`;
      trendLabel.textContent = 'vs previous period';
    } else {
      trendEl.textContent = 'n/a';
      trendLabel.textContent = 'no previous data';
    }

    // Daily waste line chart
    renderWasteLineChart(data.daily_series);

    // Meal type bar chart (from comparison endpoint)
    loadMealTypeChart(from, to);

    // Recent meals table
    renderRecentMeals(data.recent_meals);

    // Alerts panel
    renderDbAlerts(data.alerts);

  } catch (e) {
    console.error('Dashboard load error', e);
  }
}

function renderWasteLineChart(series) {
  destroyChart('wasteLineChart');
  const labels = series.map(r => r.date);
  const waste  = series.map(r => r.waste_kg);
  const ma7    = series.map(r => r.waste_kg_7ma);

  const ctx = document.getElementById('wasteLineChart').getContext('2d');
  charts['wasteLineChart'] = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [
        {
          label: 'Daily Waste (kg)',
          data: waste,
          borderColor: '#dc3545',
          backgroundColor: 'rgba(220,53,69,0.1)',
          fill: true,
          tension: 0.3,
          pointRadius: 3,
        },
        {
          label: '7-day Moving Avg',
          data: ma7,
          borderColor: '#fd7e14',
          borderDash: [5, 5],
          fill: false,
          tension: 0.3,
          pointRadius: 0,
        }
      ]
    },
    options: {
      responsive: true,
      plugins: {
        legend: { position: 'top' },
        tooltip: { mode: 'index', intersect: false }
      },
      scales: {
        x: { title: { display: true, text: 'Date' } },
        y: { title: { display: true, text: 'Waste (kg)' }, beginAtZero: true }
      }
    }
  });
}

async function loadMealTypeChart(from, to) {
  try {
    const data = await api(`/api/analytics/meal-type-comparison?from=${from}&to=${to}`);
    destroyChart('mealTypeChart');
    const ctx = document.getElementById('mealTypeChart').getContext('2d');
    charts['mealTypeChart'] = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: data.comparison.map(r => r.meal_type),
        datasets: [{
          label: 'Avg Waste (kg)',
          data: data.comparison.map(r => r.avg_waste_kg),
          backgroundColor: data.comparison.map(r => wastePctColor(r.avg_waste_pct)),
        }]
      },
      options: {
        responsive: true,
        plugins: { legend: { display: false } },
        scales: {
          x: { title: { display: true, text: 'Meal Type' } },
          y: { title: { display: true, text: 'Avg Waste (kg)' }, beginAtZero: true }
        }
      }
    });
  } catch (e) { console.warn('Meal type chart error', e); }
}

function renderRecentMeals(meals) {
  const tbody = document.getElementById('recent-meals-tbody');
  if (!meals || meals.length === 0) {
    tbody.innerHTML = '<tr><td colspan="8" class="empty-state">No meals yet. Upload a timetable or add a meal.</td></tr>';
    return;
  }
  tbody.innerHTML = meals.map(m => `
    <tr>
      <td>${m.meal_date}</td>
      <td>${m.meal_type}</td>
      <td>${fmt(m.total_served_kg, 2)}</td>
      <td>${fmt(m.total_waste_kg, 2)}</td>
      <td>${statusBadge(m.waste_percent_of_served)}</td>
      <td>${m.estimated_events ?? 'n/a'}</td>
      <td>${m.waste_g_per_event !== null ? fmt(m.waste_g_per_event, 1) : 'n/a'}</td>
      <td>${m.source === 'manual' ? '' : `<span class="badge badge-simulated">SIMULATED</span>`}</td>
    </tr>`).join('');
}

function renderDbAlerts(alerts) {
  const panel = document.getElementById('db-alerts-panel');
  if (!alerts || alerts.length === 0) {
    panel.innerHTML = '<p class="text-success p-3 mb-0"><i class="bi bi-check-circle me-1"></i>No unresolved alerts.</p>';
    return;
  }
  panel.innerHTML = alerts.map(a => `
    <div class="d-flex align-items-start gap-2 p-2 border-bottom">
      <span class="badge ${a.alert_type === 'high_waste' ? 'bg-danger' : 'bg-warning text-dark'}">${a.alert_type}</span>
      <div class="flex-grow-1 small">${a.message}</div>
      <button class="btn btn-sm btn-outline-success py-0" onclick="resolveAlert(${a.alert_id})">Resolve</button>
    </div>`).join('');
}

async function resolveAlert(id) {
  await api(`/api/alerts/${id}/resolve`, { method: 'POST' });
  loadDashboard();
  if (currentPage === 'alerts') loadAlerts();
}

// Auto-refresh every 10 seconds
function startAutoRefresh() {
  stopAutoRefresh();
  autoRefreshTimer = setInterval(() => {
    if (currentPage === 'dashboard') loadDashboard();
  }, 10000);
  document.getElementById('autoRefreshBadge').classList.remove('d-none');
}

function stopAutoRefresh() {
  if (autoRefreshTimer) clearInterval(autoRefreshTimer);
  document.getElementById('autoRefreshBadge').classList.add('d-none');
}

// =============================================================
// SIMULATE DEVICE
// =============================================================
async function simulateDevice() {
  const plateG  = parseFloat(document.getElementById('sim-plate-g').value) || 120;
  const plates  = parseInt(document.getElementById('sim-plates').value)    || 80;
  const mealId  = document.getElementById('sim-meal-id').value;

  // Add Â±20% random variation to make it realistic
  const variation    = 0.8 + Math.random() * 0.4;
  const totalWeightG = Math.round(plateG * plates * variation);
  const events       = Math.round(plates * (0.85 + Math.random() * 0.3));

  const body = {
    device_id:        'SIM-001',
    timestamp:        new Date().toISOString(),
    total_weight_g:   totalWeightG,
    estimated_events: events,
  };
  if (mealId) body.meal_id = parseInt(mealId);

  try {
    const res = await api('/api/sensor/readings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
    document.getElementById('sim-result').innerHTML =
      `<div class="alert alert-success alert-sm py-1 small">
        Sent: ${totalWeightG}g total, ${events} estimated events â†’ waste_id ${res.waste_id}
       </div>`;
    startAutoRefresh();
    loadDashboard();
  } catch (e) {
    document.getElementById('sim-result').innerHTML =
      `<div class="alert alert-danger alert-sm py-1 small">${e.message}</div>`;
  }
}

// =============================================================
// TRENDS
// =============================================================
async function loadTrends() {
  initDateInputs('tr-from', 'tr-to');
  const from     = document.getElementById('tr-from').value;
  const to       = document.getElementById('tr-to').value;
  const mealType = document.getElementById('tr-meal-type').value;

  let url = `/api/analytics/waste-trends?from=${from}&to=${to}`;
  if (mealType) url += `&meal_type=${encodeURIComponent(mealType)}`;

  // Update CSV export link
  let csvUrl = `/api/export/meals.csv?from=${from}&to=${to}`;
  if (mealType) csvUrl += `&meal_type=${encodeURIComponent(mealType)}`;
  document.getElementById('trends-csv-btn').href = csvUrl;

  try {
    const data = await api(url);
    const series = data.series;

    // Served vs Wasted chart
    destroyChart('servedWastedChart');
    const ctx1 = document.getElementById('servedWastedChart').getContext('2d');
    charts['servedWastedChart'] = new Chart(ctx1, {
      type: 'bar',
      data: {
        labels: series.map(r => r.date),
        datasets: [
          { label: 'Served (kg)', data: series.map(r => r.served_kg), backgroundColor: 'rgba(13,110,253,0.6)' },
          { label: 'Wasted (kg)', data: series.map(r => r.waste_kg),  backgroundColor: 'rgba(220,53,69,0.6)' }
        ]
      },
      options: {
        responsive: true,
        plugins: { legend: { position: 'top' }, tooltip: { mode: 'index' } },
        scales: {
          x: { title: { display: true, text: 'Date' } },
          y: { title: { display: true, text: 'kg' }, beginAtZero: true }
        }
      }
    });

    // Waste % trend chart with linear trend line
    const trendData = buildTrendLine(series.map(r => r.waste_pct));
    destroyChart('wastePctChart');
    const ctx2 = document.getElementById('wastePctChart').getContext('2d');
    charts['wastePctChart'] = new Chart(ctx2, {
      type: 'line',
      data: {
        labels: series.map(r => r.date),
        datasets: [
          {
            label: 'Waste % of Served',
            data: series.map(r => r.waste_pct),
            borderColor: '#dc3545',
            backgroundColor: 'rgba(220,53,69,0.1)',
            fill: true,
            tension: 0.3,
            pointRadius: 3,
          },
          {
            label: 'Trend Line',
            data: trendData,
            borderColor: '#6f42c1',
            borderDash: [6, 3],
            fill: false,
            pointRadius: 0,
          }
        ]
      },
      options: {
        responsive: true,
        plugins: { legend: { position: 'top' } },
        scales: {
          x: { title: { display: true, text: 'Date' } },
          y: { title: { display: true, text: 'Waste %' }, beginAtZero: true }
        }
      }
    });
    document.getElementById('trend-label').textContent = data.trend?.label || '';

    // Waste per diner chart
    destroyChart('gpdChart');
    const ctx3 = document.getElementById('gpdChart').getContext('2d');
    charts['gpdChart'] = new Chart(ctx3, {
      type: 'line',
      data: {
        labels: series.map(r => r.date),
        datasets: [{
          label: 'Waste per Est. Diner (g)',
          data: series.map(r => r.waste_g_per_event),
          borderColor: '#fd7e14',
          backgroundColor: 'rgba(253,126,20,0.1)',
          fill: true,
          tension: 0.3,
          pointRadius: 3,
          spanGaps: true,
        }]
      },
      options: {
        responsive: true,
        plugins: { legend: { position: 'top' } },
        scales: {
          x: { title: { display: true, text: 'Date' } },
          y: { title: { display: true, text: 'g / event' }, beginAtZero: true }
        }
      }
    });

    // Best / worst days
    const sorted = [...series].filter(r => r.waste_pct !== null).sort((a, b) => a.waste_pct - b.waste_pct);
    renderBestWorstDays(sorted.slice(0, 5), sorted.slice(-5).reverse());

    // Load meal-type comparison and heatmap
    loadMealTypeCompChart(from, to);
    loadHeatmap(from, to);

  } catch (e) { console.error('Trends error', e); }
}

// Build a simple linear trend line array from y-values
function buildTrendLine(values) {
  const clean = values.map((v, i) => [i, v]).filter(p => p[1] !== null);
  if (clean.length < 2) return values.map(() => null);
  const n = clean.length;
  const xm = clean.reduce((s, p) => s + p[0], 0) / n;
  const ym = clean.reduce((s, p) => s + p[1], 0) / n;
  const ssxy = clean.reduce((s, p) => s + (p[0] - xm) * (p[1] - ym), 0);
  const ssxx = clean.reduce((s, p) => s + (p[0] - xm) ** 2, 0);
  if (ssxx === 0) return values.map(() => ym);
  const b = ssxy / ssxx;
  const a = ym - b * xm;
  return values.map((_, i) => parseFloat((a + b * i).toFixed(2)));
}

async function loadMealTypeCompChart(from, to) {
  try {
    const data = await api(`/api/analytics/meal-type-comparison?from=${from}&to=${to}`);
    destroyChart('mealTypeCompChart');
    const ctx = document.getElementById('mealTypeCompChart').getContext('2d');
    charts['mealTypeCompChart'] = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: data.comparison.map(r => r.meal_type),
        datasets: [{
          label: 'Avg Waste %',
          data: data.comparison.map(r => r.avg_waste_pct),
          backgroundColor: data.comparison.map(r => wastePctColor(r.avg_waste_pct)),
        }]
      },
      options: {
        responsive: true,
        plugins: { legend: { display: false } },
        scales: {
          x: { title: { display: true, text: 'Meal Type' } },
          y: { title: { display: true, text: 'Avg Waste %' }, beginAtZero: true }
        }
      }
    });
  } catch (e) { console.warn('Meal type comp chart error', e); }
}

async function loadHeatmap(from, to) {
  try {
    const data = await api(`/api/analytics/weekday-heatmap?from=${from}&to=${to}`);
    const rows = data.heatmap;
    if (!rows.length) {
      document.getElementById('heatmap-container').innerHTML = '<p class="text-muted">Not enough data for heatmap.</p>';
      return;
    }
    // Build unique weekdays and meal types
    const days  = ['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
    const types = [...new Set(rows.map(r => r.meal_type))];
    // Build lookup
    const lookup = {};
    rows.forEach(r => { lookup[`${r.weekday}|${r.meal_type}`] = r.avg_waste_pct; });

    // Find max for colour scaling
    const vals = rows.map(r => r.avg_waste_pct).filter(v => v !== null);
    const maxV = Math.max(...vals, 1);

    let html = '<table class="table table-bordered heatmap-table"><thead><tr><th>Day</th>';
    types.forEach(t => { html += `<th>${t}</th>`; });
    html += '</tr></thead><tbody>';
    days.forEach(day => {
      html += `<tr><td class="fw-semibold">${day}</td>`;
      types.forEach(t => {
        const v = lookup[`${day}|${t}`];
        if (v === undefined) { html += '<td class="text-muted">-</td>'; return; }
        const intensity = Math.min(v / maxV, 1);
        const r = Math.round(220 * intensity);
        const g = Math.round(53 + (139 - 53) * (1 - intensity));
        const b = Math.round(69 * intensity);
        html += `<td style="background:rgb(${r},${g},${b});color:#fff" title="${day} ${t}: ${v}%">${v}%</td>`;
      });
      html += '</tr>';
    });
    html += '</tbody></table>';
    document.getElementById('heatmap-container').innerHTML = html;
  } catch (e) { console.warn('Heatmap error', e); }
}

function renderBestWorstDays(best, worst) {
  const bestEl  = document.getElementById('best-days-list');
  const worstEl = document.getElementById('worst-days-list');
  bestEl.innerHTML = best.map(r =>
    `<div class="list-group-item d-flex justify-content-between">
       <span>${r.date}</span>
       <span class="badge badge-good">${fmt(r.waste_pct, 1)}%</span>
     </div>`).join('') || '<div class="list-group-item text-muted">No data</div>';
  worstEl.innerHTML = worst.map(r =>
    `<div class="list-group-item d-flex justify-content-between">
       <span>${r.date}</span>
       <span class="badge badge-bad">${fmt(r.waste_pct, 1)}%</span>
     </div>`).join('') || '<div class="list-group-item text-muted">No data</div>';
}

// =============================================================
// ADD MEAL
// =============================================================
let dishRowCount = 0;
let allDishes = [];

async function initAddMeal() {
  // Set today's date
  const today = new Date().toISOString().slice(0, 10);
  const dateEl = document.getElementById('am-date');
  if (dateEl && !dateEl.value) dateEl.value = today;

  // Load dishes for autocomplete
  try {
    allDishes = await api('/api/dishes');
  } catch (e) { allDishes = []; }

  // Add first dish row if empty
  if (document.getElementById('dish-rows').children.length === 0) {
    addDishRow();
  }
}

function addDishRow() {
  dishRowCount++;
  const id   = dishRowCount;
  const list = document.getElementById('dish-names-datalist') || createDishDatalist();
  const row  = document.createElement('div');
  row.className = 'row g-2 mb-2 dish-row align-items-end';
  row.dataset.rowId = id;
  row.innerHTML = `
    <div class="col-sm-5">
      <input type="text" class="form-control form-control-sm dish-name-input"
             list="dish-names-datalist" placeholder="Dish name" required
             oninput="updateTotal()">
    </div>
    <div class="col-sm-3">
      <div class="input-group input-group-sm">
        <input type="number" class="form-control dish-weight-input"
               step="0.001" min="0" placeholder="Weight" oninput="updateTotal()">
        <select class="form-select dish-unit-select" style="max-width:60px" onchange="updateTotal()">
          <option value="kg">kg</option>
          <option value="g">g</option>
        </select>
      </div>
    </div>
    <div class="col-sm-3">
      <input type="number" class="form-control form-control-sm dish-leftover-input"
             step="0.001" min="0" placeholder="Vessel leftover (kg)">
    </div>
    <div class="col-sm-1">
      <button type="button" class="btn btn-sm btn-outline-danger" onclick="removeDishRow(${id})">
        <i class="bi bi-trash"></i>
      </button>
    </div>`;
  document.getElementById('dish-rows').appendChild(row);
}

function createDishDatalist() {
  const dl = document.createElement('datalist');
  dl.id = 'dish-names-datalist';
  allDishes.forEach(d => {
    const opt = document.createElement('option');
    opt.value = d.dish_name;
    dl.appendChild(opt);
  });
  document.body.appendChild(dl);
  return dl;
}

function removeDishRow(id) {
  const row = document.querySelector(`.dish-row[data-row-id="${id}"]`);
  if (row) row.remove();
  updateTotal();
}

function updateTotal() {
  let total = 0;
  document.querySelectorAll('.dish-row').forEach(row => {
    const w    = parseFloat(row.querySelector('.dish-weight-input').value) || 0;
    const unit = row.querySelector('.dish-unit-select').value;
    total += unit === 'g' ? w / 1000 : w;
  });
  document.getElementById('am-total-served').textContent = total.toFixed(3);
}

async function submitMeal(e) {
  e.preventDefault();
  const mealDate   = document.getElementById('am-date').value;
  const mealTypeId = document.getElementById('am-meal-type').value;
  const waste      = parseFloat(document.getElementById('am-waste').value) || null;
  const events     = parseInt(document.getElementById('am-events').value)  || null;
  const method     = document.getElementById('am-count-method').value;
  const notes      = document.getElementById('am-notes').value;

  // Collect dishes
  const dishes = [];
  let valid = true;
  document.querySelectorAll('.dish-row').forEach(row => {
    const name     = row.querySelector('.dish-name-input').value.trim();
    const w        = parseFloat(row.querySelector('.dish-weight-input').value) || 0;
    const unit     = row.querySelector('.dish-unit-select').value;
    const leftover = parseFloat(row.querySelector('.dish-leftover-input').value) || null;
    if (!name) { valid = false; return; }
    const kg = unit === 'g' ? w / 1000 : w;
    // Find dish_id from allDishes, or we'll need to create it
    const found = allDishes.find(d => d.dish_name.toLowerCase() === name.toLowerCase());
    dishes.push({ dish_name: name, dish_id: found ? found.dish_id : null, served_weight_kg: kg, leftover_kg: leftover });
  });

  if (!valid || dishes.length === 0) {
    alert('Please fill in all dish names.');
    return;
  }

  // Auto-create dishes that don't exist yet
  for (const dish of dishes) {
    if (!dish.dish_id) {
      try {
        const res = await api('/api/dishes', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ dish_name: dish.dish_name })
        });
        dish.dish_id = res.dish_id;
        allDishes.push({ dish_id: res.dish_id, dish_name: dish.dish_name });
      } catch (err) {
        // Dish might already exist â€” fetch its ID
        const existing = await api('/api/dishes');
        const found = existing.find(d => d.dish_name.toLowerCase() === dish.dish_name.toLowerCase());
        if (found) dish.dish_id = found.dish_id;
      }
    }
  }

  const body = {
    meal_date:        mealDate,
    meal_type_id:     parseInt(mealTypeId),
    source:           'manual',
    notes,
    dishes:           dishes.map(d => ({ dish_id: d.dish_id, served_weight_kg: d.served_weight_kg, leftover_kg: d.leftover_kg })),
    total_waste_kg:   waste,
    estimated_events: events,
    count_method:     method
  };

  try {
    const res = await api('/api/meals', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
    const m = res.meal;
    document.getElementById('am-result').classList.remove('d-none');
    document.getElementById('am-result-detail').innerHTML = `
      Waste: <strong>${fmt(m.waste_percent_of_served, 1)}%</strong> of served &nbsp;|&nbsp;
      Waste/event: <strong>${m.waste_g_per_event !== null ? fmt(m.waste_g_per_event, 1) + 'g' : 'n/a'}</strong>
      ${res.comparison ? `&nbsp;|&nbsp; <em>${res.comparison}</em>` : ''}`;
    // Reset form
    document.getElementById('dish-rows').innerHTML = '';
    dishRowCount = 0;
    addDishRow();
    updateTotal();
  } catch (err) {
    alert('Error saving meal: ' + err.message);
  }
}

async function useLiveSensor() {
  document.getElementById('sensor-status').textContent = 'Fetching...';
  // The latest sensor reading is the most recent PlateWaste with source=sensor
  try {
    const meals = await api('/api/meals?per_page=1');
    document.getElementById('sensor-status').textContent = 'No live sensor data available (use Simulate Device).';
  } catch (e) {
    document.getElementById('sensor-status').textContent = 'Sensor unavailable.';
  }
}

async function showAddMealTypeModal() {
  const modal = new bootstrap.Modal(document.getElementById('addMealTypeModal'));
  modal.show();
}

async function saveNewMealType() {
  const name  = document.getElementById('new-mt-name').value.trim();
  const time  = document.getElementById('new-mt-time').value;
  const order = parseInt(document.getElementById('new-mt-order').value) || 0;
  if (!name) { alert('Name is required'); return; }
  try {
    await api('/api/meal-types', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, typical_start_time: time || null, sort_order: order })
    });
    bootstrap.Modal.getInstance(document.getElementById('addMealTypeModal')).hide();
    await populateMealTypeDropdowns();
    loadSettings();
  } catch (e) { alert(e.message); }
}

// =============================================================
// UPLOAD TIMETABLE
// =============================================================
let uploadPreviewData = null;

function showUploadStep(n) {
  document.querySelectorAll('.upload-step').forEach((el, i) => {
    el.classList.toggle('active', i + 1 === n);
  });
}

async function previewUpload() {
  const fileInput = document.getElementById('upload-file');
  if (!fileInput.files.length) { alert('Please choose a file first.'); return; }

  const formData = new FormData();
  formData.append('file', fileInput.files[0]);

  try {
    const data = await fetch('/api/timetable/preview', { method: 'POST', body: formData })
      .then(r => r.json());

    uploadPreviewData = data;

    // New items notice
    let newItemsHtml = '';
    if (data.new_meal_types?.length)
      newItemsHtml += `<div class="alert alert-info py-1 small">New meal types will be created: <strong>${data.new_meal_types.join(', ')}</strong></div>`;
    if (data.new_dishes?.length)
      newItemsHtml += `<div class="alert alert-info py-1 small">New dishes will be created: <strong>${data.new_dishes.join(', ')}</strong></div>`;
    document.getElementById('upload-new-items').innerHTML = newItemsHtml;

    // Preview table
    const preview = data.preview || [];
    const head = document.getElementById('upload-preview-head');
    const body = document.getElementById('upload-preview-body');
    if (preview.length) {
      head.innerHTML = Object.keys(preview[0]).map(k => `<th>${k}</th>`).join('');
      body.innerHTML = preview.map(row =>
        `<tr>${Object.values(row).map(v => `<td>${v ?? ''}</td>`).join('')}</tr>`
      ).join('');
    }

    // Errors
    const errDiv = document.getElementById('upload-errors');
    if (data.errors?.length) {
      errDiv.innerHTML = `<div class="alert alert-warning py-1 small">
        <strong>${data.errors.length} row(s) will be skipped:</strong>
        <ul class="mb-0 mt-1">${data.errors.map(e => `<li>Row ${e.row}: ${e.reason}</li>`).join('')}</ul>
        <a href="#" onclick="downloadErrorReport(event)">Download error report</a>
      </div>`;
    } else {
      errDiv.innerHTML = '<div class="alert alert-success py-1 small">All rows are valid.</div>';
    }

    showUploadStep(2);
  } catch (e) { alert('Preview failed: ' + e.message); }
}

function downloadErrorReport(e) {
  e.preventDefault();
  if (!uploadPreviewData?.errors?.length) return;
  const csv = 'row,reason\n' + uploadPreviewData.errors.map(r => `${r.row},"${r.reason}"`).join('\n');
  const blob = new Blob([csv], { type: 'text/csv' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'upload_errors.csv';
  a.click();
}

async function confirmUpload() {
  const fileInput = document.getElementById('upload-file');
  if (!fileInput.files.length) return;

  const formData = new FormData();
  formData.append('file', fileInput.files[0]);

  try {
    const data = await fetch('/api/timetable/confirm', { method: 'POST', body: formData })
      .then(r => r.json());

    document.getElementById('upload-result').innerHTML = `
      <div class="alert ${data.rows_failed > 0 ? 'alert-warning' : 'alert-success'}">
        <strong>${data.message}</strong><br>
        Batch ID: ${data.batch_id}
        ${data.errors?.length ? `<br><small>${data.errors.length} rows skipped â€” <a href="#" onclick="downloadErrorReport(event)">download report</a></small>` : ''}
      </div>`;
    showUploadStep(3);
    loadBatchHistory();
  } catch (e) { alert('Import failed: ' + e.message); }
}

function resetUpload() {
  document.getElementById('upload-file').value = '';
  uploadPreviewData = null;
  showUploadStep(1);
}

async function loadBatchHistory() {
  try {
    const batches = await api('/api/timetable/batches');
    const tbody = document.getElementById('batch-history-tbody');
    if (!batches.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="text-center text-muted py-2">No uploads yet.</td></tr>';
      return;
    }
    tbody.innerHTML = batches.map(b => `
      <tr>
        <td>${b.batch_id}</td>
        <td>${b.filename}</td>
        <td>${b.uploaded_at}</td>
        <td class="text-success">${b.rows_ok}</td>
        <td class="text-danger">${b.rows_failed}</td>
        <td>
          <button class="btn btn-sm btn-outline-danger py-0"
                  onclick="undoBatch(${b.batch_id}, '${b.filename}')">
            <i class="bi bi-arrow-counterclockwise"></i> Undo
          </button>
        </td>
      </tr>`).join('');
  } catch (e) { console.warn('Batch history error', e); }
}

async function undoBatch(id, filename) {
  if (!confirm(`Undo upload "${filename}"? This will delete all meals created by this upload.`)) return;
  try {
    await api(`/api/timetable/batch/${id}`, { method: 'DELETE' });
    loadBatchHistory();
  } catch (e) { alert('Undo failed: ' + e.message); }
}

// =============================================================
// MEALS HISTORY
// =============================================================
let mealsPage = 1;

async function loadMeals(page = 1) {
  mealsPage = page;
  initDateInputs('ml-from', 'ml-to');
  const from     = document.getElementById('ml-from').value;
  const to       = document.getElementById('ml-to').value;
  const mealType = document.getElementById('ml-meal-type').value;

  let url = `/api/meals?from=${from}&to=${to}&page=${page}&per_page=20`;
  if (mealType) url += `&meal_type=${encodeURIComponent(mealType)}`;

  // Update export link
  let exportUrl = `/api/export/meals.csv?from=${from}&to=${to}`;
  if (mealType) exportUrl += `&meal_type=${encodeURIComponent(mealType)}`;
  document.getElementById('meals-export-btn').href = exportUrl;

  try {
    const data = await api(url);
    const tbody = document.getElementById('meals-tbody');

    if (!data.meals.length) {
      tbody.innerHTML = '<tr><td colspan="9" class="empty-state py-3 text-center text-muted">No meals found. Upload a timetable or add a meal.</td></tr>';
    } else {
      tbody.innerHTML = data.meals.map(m => `
        <tr>
          <td>${m.meal_date}</td>
          <td>${m.meal_type}</td>
          <td>${fmt(m.total_served_kg, 2)}</td>
          <td>${fmt(m.total_waste_kg, 2)}</td>
          <td>${statusBadge(m.waste_percent_of_served)}</td>
          <td>${m.estimated_events ?? 'n/a'}</td>
          <td>${m.waste_g_per_event !== null ? fmt(m.waste_g_per_event, 1) : 'n/a'}</td>
          <td>${m.source !== 'sensor' ? '<span class="badge badge-simulated">SIM</span>' : '<span class="badge bg-success">Sensor</span>'}</td>
          <td>
            <button class="btn btn-sm btn-outline-primary py-0" onclick="openMealDrawer(${m.meal_id})">
              <i class="bi bi-eye"></i>
            </button>
            <button class="btn btn-sm btn-outline-danger py-0" onclick="deleteMeal(${m.meal_id})">
              <i class="bi bi-trash"></i>
            </button>
          </td>
        </tr>`).join('');
    }

    document.getElementById('meals-count').textContent =
      `Showing ${data.meals.length} of ${data.total} meals`;

    // Pagination
    const totalPages = Math.ceil(data.total / data.per_page);
    const pagDiv = document.getElementById('meals-pagination');
    pagDiv.innerHTML = '';
    for (let p = 1; p <= totalPages; p++) {
      const btn = document.createElement('button');
      btn.className = `btn btn-sm ${p === page ? 'btn-primary' : 'btn-outline-secondary'}`;
      btn.textContent = p;
      btn.onclick = () => loadMeals(p);
      pagDiv.appendChild(btn);
    }
  } catch (e) { console.error('Meals load error', e); }
}

async function openMealDrawer(mealId) {
  const offcanvas = new bootstrap.Offcanvas(document.getElementById('mealDrawer'));
  document.getElementById('mealDrawerBody').innerHTML = 'Loading...';
  offcanvas.show();
  try {
    const m = await api(`/api/meals/${mealId}`);
    document.getElementById('mealDrawerTitle').textContent = `${m.meal_date} â€” ${m.meal_type}`;
    document.getElementById('mealDrawerBody').innerHTML = `
      <dl class="row small">
        <dt class="col-5">Served</dt><dd class="col-7">${fmt(m.total_served_kg, 3)} kg</dd>
        <dt class="col-5">Waste</dt><dd class="col-7">${fmt(m.total_waste_kg, 3)} kg</dd>
        <dt class="col-5">Waste %</dt><dd class="col-7">${statusBadge(m.waste_percent_of_served)}</dd>
        <dt class="col-5">Est. Events</dt><dd class="col-7">${m.estimated_events ?? 'n/a'}</dd>
        <dt class="col-5">g/event</dt><dd class="col-7">${m.waste_g_per_event !== null ? fmt(m.waste_g_per_event, 1) : 'n/a'}</dd>
        <dt class="col-5">Source</dt><dd class="col-7">${m.source}</dd>
      </dl>
      <strong>Menu</strong>
      <table class="table table-sm mt-1">
        <thead><tr><th>Dish</th><th>Served (kg)</th><th>Vessel Leftover (kg)</th></tr></thead>
        <tbody>
          ${(m.menu || []).map(d => `
            <tr>
              <td>${d.dish_name}</td>
              <td>${fmt(d.served_weight_kg, 3)}</td>
              <td>${d.leftover_kg !== null ? fmt(d.leftover_kg, 3) : '-'}</td>
            </tr>`).join('')}
        </tbody>
      </table>
      ${m.alerts?.length ? `<strong>Alerts</strong>
        ${m.alerts.map(a => `<div class="alert alert-warning py-1 small mt-1">${a.message}</div>`).join('')}` : ''}`;
  } catch (e) {
    document.getElementById('mealDrawerBody').innerHTML = `<p class="text-danger">${e.message}</p>`;
  }
}

async function deleteMeal(id) {
  if (!confirm('Delete this meal? This cannot be undone.')) return;
  try {
    await api(`/api/meals/${id}`, { method: 'DELETE' });
    loadMeals(mealsPage);
  } catch (e) { alert('Delete failed: ' + e.message); }
}

// =============================================================
// DISH INSIGHTS
// =============================================================
async function loadDishInsights() {
  initDateInputs('di-from', 'di-to');
  const from = document.getElementById('di-from').value;
  const to   = document.getElementById('di-to').value;

  try {
    const data = await api(`/api/analytics/dish-insights?from=${from}&to=${to}`);

    // Leftover ranking table
    const tbody = document.getElementById('dish-leftover-tbody');
    if (!data.dish_leftovers.length) {
      tbody.innerHTML = '<tr><td colspan="5" class="text-center text-muted py-3">No dish leftover data yet.</td></tr>';
    } else {
      tbody.innerHTML = data.dish_leftovers.map(d => `
        <tr>
          <td>${d.dish_name}</td>
          <td><span class="badge bg-secondary">${d.category || '-'}</span></td>
          <td>${d.meal_count} <small class="text-muted">(n)</small></td>
          <td>
            <div class="d-flex align-items-center gap-2">
              <div class="progress flex-grow-1" style="height:8px">
                <div class="progress-bar" style="width:${Math.min(d.leftover_pct, 100)}%;background:${wastePctColor(d.leftover_pct)}"></div>
              </div>
              <span style="color:${wastePctColor(d.leftover_pct)}">${fmt(d.leftover_pct, 1)}%</span>
            </div>
          </td>
          <td>${fmt(d.total_leftover_kg, 3)}</td>
        </tr>`).join('');
    }

    // Suggestions
    const sugDiv = document.getElementById('dish-suggestions');
    if (!data.suggestions.length) {
      sugDiv.innerHTML = '<p class="text-muted mb-0">No adjustments suggested â€” vessel leftovers are within normal range.</p>';
    } else {
      sugDiv.innerHTML = data.suggestions.map(s => `
        <div class="alert alert-warning py-2 mb-2">
          <strong>${s.dish_name}</strong> â€” ${s.suggestion}
          <br><small class="text-muted">${s.reasoning}</small>
        </div>`).join('');
    }
  } catch (e) { console.error('Dish insights error', e); }
}

// =============================================================
// ALERTS
// =============================================================
async function loadAlerts() {
  const status   = document.getElementById('al-status')?.value || 'open';
  const tbody    = document.getElementById('alerts-tbody');
  const countEl  = document.getElementById('alerts-count');

  try {
    const data = await api(`/api/alerts?status=${status}&per_page=50`);
    countEl.textContent = `${data.total} alert(s)`;

    if (!data.alerts.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="text-center text-muted py-3">No ${status} alerts.</td></tr>`;
      return;
    }

    tbody.innerHTML = data.alerts.map(a => `
      <tr>
        <td>${a.alert_id}</td>
        <td><span class="badge ${a.alert_type === 'high_waste' ? 'bg-danger' : 'bg-warning text-dark'}">${a.alert_type}</span></td>
        <td>${a.meal_date ? `${a.meal_date} ${a.meal_type || ''}` : '-'}</td>
        <td class="small">${a.message}</td>
        <td class="small">${a.created_at}</td>
        <td>${a.is_resolved ? '<span class="badge bg-success">Resolved</span>' : '<span class="badge bg-danger">Open</span>'}</td>
        <td>
          ${!a.is_resolved ? `<button class="btn btn-sm btn-outline-success py-0" onclick="resolveAlert(${a.alert_id})">Resolve</button>` : ''}
        </td>
      </tr>`).join('');
  } catch (e) { console.error('Alerts load error', e); }
}

// =============================================================
// SETTINGS
// =============================================================
async function loadSettings() {
  try {
    const s = await api('/api/settings');
    document.getElementById('s-pct-threshold').value = s.high_waste_pct_threshold || 30;
    document.getElementById('s-gpd-threshold').value = s.high_waste_gpd_threshold || 150;
    document.getElementById('s-min-sample').value    = s.dish_min_sample_size     || 5;
    document.getElementById('s-cost-per-kg').value   = s.cost_per_kg              || 80;
    document.getElementById('s-plate-weight').value  = s.plate_event_weight_g     || 50;
    document.getElementById('s-settling-ms').value   = s.plate_event_settling_ms  || 2000;
    const demoSel = document.getElementById('s-demo-mode');
    if (demoSel) demoSel.value = s.demo_mode || 'false';
  } catch (e) { console.warn('Settings load error', e); }

  // Load meal types table
  try {
    const types = await api('/api/meal-types');
    const tbody = document.getElementById('settings-mt-tbody');
    tbody.innerHTML = types.map(t => `
      <tr>
        <td><input type="text" class="form-control form-control-sm" value="${t.name}"
                   onblur="updateMealType(${t.meal_type_id}, 'name', this.value)"></td>
        <td><input type="time" class="form-control form-control-sm" value="${t.typical_start_time || ''}"
                   onblur="updateMealType(${t.meal_type_id}, 'typical_start_time', this.value)"></td>
        <td><input type="number" class="form-control form-control-sm" value="${t.sort_order}"
                   style="width:60px" onblur="updateMealType(${t.meal_type_id}, 'sort_order', this.value)"></td>
        <td>
          <div class="form-check form-switch">
            <input class="form-check-input" type="checkbox" ${t.is_active ? 'checked' : ''}
                   onchange="updateMealType(${t.meal_type_id}, 'is_active', this.checked ? 1 : 0)">
          </div>
        </td>
        <td>
          <button class="btn btn-sm btn-outline-danger py-0" onclick="deleteMealType(${t.meal_type_id})">
            <i class="bi bi-trash"></i>
          </button>
        </td>
      </tr>`).join('');
  } catch (e) { console.warn('Meal types load error', e); }
}

async function saveSettings() {
  const body = {
    high_waste_pct_threshold: document.getElementById('s-pct-threshold').value,
    high_waste_gpd_threshold: document.getElementById('s-gpd-threshold').value,
    dish_min_sample_size:     document.getElementById('s-min-sample').value,
    cost_per_kg:              document.getElementById('s-cost-per-kg').value,
    demo_mode:                document.getElementById('s-demo-mode').value,
  };
  try {
    await api('/api/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
    document.getElementById('settings-result').innerHTML =
      '<div class="alert alert-success py-1 small">Settings saved.</div>';
    setTimeout(() => { document.getElementById('settings-result').innerHTML = ''; }, 3000);
  } catch (e) { alert('Save failed: ' + e.message); }
}

async function updateMealType(id, field, value) {
  try {
    await api(`/api/meal-types/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ [field]: value })
    });
    await populateMealTypeDropdowns();
  } catch (e) { console.warn('Update meal type error', e); }
}

async function deleteMealType(id) {
  if (!confirm('Delete this meal type?')) return;
  try {
    await api(`/api/meal-types/${id}`, { method: 'DELETE' });
    loadSettings();
    populateMealTypeDropdowns();
  } catch (e) { alert(e.message); }
}

// =============================================================
// INIT â€” runs when the page first loads
// =============================================================
(async function init() {
  await populateMealTypeDropdowns();
  initAddMeal();
  showPage('dashboard');
  startAutoRefresh();
})();

// =============================================================
