/* MedMonitor chart helpers (Chart.js 4).
 * Colour rules: categorical hues in fixed order for identity, status colours only for
 * dose/alert state (always with a legend or axis label), single blue for single series.
 * Every chart gets hover tooltips, an HTML legend when it has 2+ series, and a table view.
 */
window.MM = (function () {
  const C = {
    series: ['#257de0', '#f47230', '#00b894'],  // categorical slots 1-3
    good: '#0aac23', critical: '#dc3c3d', warning: '#fbb315', pending: '#c2c2c2',
    surface: '#ffffff', ink: '#191919', ink2: '#666666', grid: '#e7e7e7', axis: '#c2c2c2',
  };
  const charts = {};

  Chart.defaults.font.family = 'system-ui, -apple-system, "Segoe UI", sans-serif';
  Chart.defaults.font.size = 12;
  Chart.defaults.color = C.ink2;
  Chart.defaults.maintainAspectRatio = false;
  Chart.defaults.plugins.legend.display = false;          // we draw HTML legends
  Object.assign(Chart.defaults.plugins.tooltip, {
    backgroundColor: '#ffffff', titleColor: C.ink, bodyColor: C.ink, borderColor: 'rgba(11,11,11,0.12)',
    borderWidth: 1, padding: 10, boxPadding: 4, usePointStyle: true, cornerRadius: 8,
  });

  const gridAxis = (extra = {}) => Object.assign({
    grid: { color: C.grid, drawTicks: false }, border: { color: C.axis },
    ticks: { padding: 6 }, beginAtZero: true,
  }, extra);
  const catAxis = (extra = {}) => Object.assign({
    grid: { display: false }, border: { color: C.axis }, ticks: { padding: 6, autoSkipPadding: 12 },
  }, extra);

  function render(id, config) {
    if (charts[id]) charts[id].destroy();
    charts[id] = new Chart(document.getElementById(id), config);
    legend(id, config);
    table(id, config);
    return charts[id];
  }

  function legend(id, config) {
    const el = document.getElementById('legend-' + id);
    if (!el) return;
    const ds = config.data.datasets;
    el.innerHTML = ds.length < 2 ? '' : ds.map(d =>
      `<span><i style="background:${d.legendColor || d.borderColor || d.backgroundColor}"></i>${d.label}</span>`).join('');
  }

  function table(id, config) {
    const el = document.getElementById(id + '-table');
    if (!el) return;
    const { labels, datasets } = config.data;
    const head = '<tr><th></th>' + datasets.map(d => `<th class="text-end">${d.label}</th>`).join('') + '</tr>';
    const rows = labels.map((l, i) => '<tr><td>' + l + '</td>' +
      datasets.map(d => `<td class="text-end tabnum">${d.data[i] ?? '-'}</td>`).join('') + '</tr>').join('');
    el.innerHTML = labels.length
      ? `<table class="table table-sm mb-0"><thead>${head}</thead><tbody>${rows}</tbody></table>`
      : '<p class="empty">No data for this selection.</p>';
  }

  // "Show table" buttons toggle between the chart and its data table
  document.addEventListener('click', e => {
    const btn = e.target.closest('[data-table-toggle]');
    if (!btn) return;
    const id = btn.dataset.tableToggle;
    const t = document.getElementById(id + '-table');
    const box = document.getElementById(id).parentElement;
    const showTable = t.classList.contains('d-none');
    t.classList.toggle('d-none', !showTable);
    box.classList.toggle('d-none', showTable);
    btn.textContent = showTable ? 'Show chart' : 'Show table';
  });

  // Stacked columns; only the top segment gets the 4px rounded data-end,
  // and a 2px surface-coloured edge separates the segments.
  function stackedBars(id, labels, parts) {
    const datasets = parts.map((p, i) => ({
      label: p.label, data: p.data, backgroundColor: p.color, legendColor: p.color,
      borderColor: C.surface, borderWidth: { top: i ? 2 : 0 },
      borderRadius: i === parts.length - 1 ? { topLeft: 4, topRight: 4 } : 0, borderSkipped: false,
      maxBarThickness: 24, stack: 's',
    }));
    return render(id, {
      type: 'bar', data: { labels, datasets },
      options: {
        interaction: { mode: 'index', intersect: false },
        scales: { x: catAxis({ stacked: true }), y: gridAxis({ stacked: true, ticks: { precision: 0, padding: 6 } }) },
      },
    });
  }

  function dailyChart(id, d) {
    return stackedBars(id, d.days, [
      { label: 'Taken', data: d.daily.map(x => x.taken), color: C.good },
      { label: 'Missed', data: d.daily.map(x => x.missed), color: C.critical },
      { label: 'Pending', data: d.daily.map(x => x.pending), color: C.pending },
    ]);
  }

  function hourlyChart(id, d) {
    const hours = d.hourly.map((h, i) => ({ ...h, i })).filter(h => h.taken + h.missed > 0);
    return stackedBars(id, hours.map(h => String(h.i).padStart(2, '0') + ':00'), [
      { label: 'Taken', data: hours.map(h => h.taken), color: C.good },
      { label: 'Missed', data: hours.map(h => h.missed), color: C.critical },
    ]);
  }

  function alertsChart(id, d) {
    const line = (label, key, color) => ({
      label, data: d.alerts_daily.map(x => x[key]), borderColor: color, backgroundColor: color,
      borderWidth: 2, cubicInterpolationMode: 'monotone', pointRadius: 0, pointHoverRadius: 5,
      pointHoverBorderColor: C.surface, pointHoverBorderWidth: 2,
    });
    return render(id, {
      type: 'line',
      data: { labels: d.days, datasets: [line('Missed dose', 'missed_dose', C.series[0]),
                                         line('Wrong compartment', 'wrong_compartment', C.series[1])] },
      options: {
        interaction: { mode: 'index', intersect: false },
        scales: { x: catAxis(), y: gridAxis({ ticks: { precision: 0, padding: 6 } }) },
      },
    });
  }

  // Single-series horizontal bars (one colour, the axis names the bars)
  function hbar(id, labels, values, label, fmtv) {
    return render(id, {
      type: 'bar',
      data: { labels, datasets: [{ label, data: values, backgroundColor: C.series[0], maxBarThickness: 18,
                                   borderRadius: { topRight: 4, bottomRight: 4 }, borderSkipped: false }] },
      options: {
        indexAxis: 'y',
        plugins: { tooltip: { callbacks: { label: c => ' ' + label + ': ' + fmtv(c.parsed.x) } } },
        scales: { y: catAxis({ ticks: { autoSkip: false, padding: 6 } }),
                  x: gridAxis({ ticks: { callback: v => fmtv(v), padding: 6, precision: 0 } }) },
      },
    });
  }

  function statusChart(id, s) {
    const labels = ['Open', 'Acknowledged', 'Resolved'];
    return render(id, {
      type: 'bar',
      data: { labels, datasets: [{ label: 'Alerts', data: [s.open || 0, s.acknowledged || 0, s.resolved || 0],
                                   backgroundColor: [C.critical, C.warning, C.good], maxBarThickness: 18,
                                   borderRadius: { topRight: 4, bottomRight: 4 }, borderSkipped: false }] },
      options: { indexAxis: 'y', scales: { y: catAxis(), x: gridAxis({ ticks: { precision: 0, padding: 6 } }) } },
    });
  }

  return { dailyChart, hourlyChart, alertsChart, hbar, statusChart, colors: C };
})();
