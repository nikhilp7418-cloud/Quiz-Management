/**
 * Lightweight, zero-dependency Canvas Charts for QuizFlow
 * Supports Bar, Line, and Doughnut charts with high-DPI rendering & tooltips.
 */
(function (global) {
  function getTooltip() {
    let tip = document.getElementById("chartTooltip");
    if (!tip) {
      tip = document.createElement("div");
      tip.id = "chartTooltip";
      tip.className = "chart-tooltip";
      document.body.appendChild(tip);
    }
    return tip;
  }

  function setupCanvas(canvas) {
    const parent = canvas.parentElement;
    const width = parent ? parent.clientWidth : 480;
    const height = parent ? parent.clientHeight : 260;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    canvas.style.width = width + "px";
    canvas.style.height = height + "px";
    const ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);
    return { ctx, width, height };
  }

  function drawEmpty(ctx, width, height, message) {
    ctx.fillStyle = "#94a3b8";
    ctx.font = "500 14px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(message || "No data available yet", width / 2, height / 2);
  }

  function renderBarChart(canvasId, { labels = [], values = [], color = "#6d28d9", unit = "%", maxVal = 100 }) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const { ctx, width, height } = setupCanvas(canvas);
    ctx.clearRect(0, 0, width, height);

    if (!labels.length || !values.length) {
      drawEmpty(ctx, width, height, "No quiz analytics to display yet.");
      return;
    }

    const pad = { top: 20, right: 18, bottom: 44, left: 42 };
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;
    const yMax = Math.max(maxVal, ...values, 10);

    // Horizontal grid lines
    ctx.strokeStyle = "#e2e8f0";
    ctx.lineWidth = 1;
    ctx.fillStyle = "#64748b";
    ctx.font = "11px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";

    for (let i = 0; i <= 4; i++) {
      const y = pad.top + plotH - (plotH * i) / 4;
      const tickVal = Math.round((yMax * i) / 4);
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(width - pad.right, y);
      ctx.stroke();
      ctx.fillText(tickVal + unit, pad.left - 6, y);
    }

    const slotW = plotW / labels.length;
    const barW = Math.min(48, slotW * 0.56);
    const hitBoxes = [];

    labels.forEach((label, i) => {
      const val = Number(values[i] || 0);
      const barH = Math.max(2, (val / yMax) * plotH);
      const x = pad.left + slotW * i + (slotW - barW) / 2;
      const y = pad.top + plotH - barH;

      const grad = ctx.createLinearGradient(0, y, 0, pad.top + plotH);
      grad.addColorStop(0, "#7c3aed");
      grad.addColorStop(1, "#1e3a8a");
      ctx.fillStyle = Array.isArray(color) ? color[i % color.length] : grad;

      ctx.beginPath();
      const r = Math.min(6, barW / 2, barH);
      ctx.moveTo(x, y + r);
      ctx.arcTo(x, y, x + r, y, r);
      ctx.arcTo(x + barW, y, x + barW, y + r, r);
      ctx.lineTo(x + barW, pad.top + plotH);
      ctx.lineTo(x, pad.top + plotH);
      ctx.closePath();
      ctx.fill();

      // X label
      ctx.fillStyle = "#475569";
      ctx.font = "11px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "top";
      const shortLabel = label.length > 14 ? label.slice(0, 13) + "…" : label;
      ctx.fillText(shortLabel, x + barW / 2, pad.top + plotH + 8);

      hitBoxes.push({ x, y, w: barW, h: barH, label, val });
    });

    const tip = getTooltip();
    canvas.onmousemove = function (e) {
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;
      const hit = hitBoxes.find((b) => mx >= b.x && mx <= b.x + b.w && my >= b.y - 10 && my <= pad.top + plotH);
      if (hit) {
        tip.style.display = "block";
        tip.textContent = `${hit.label}: ${hit.val}${unit}`;
        tip.style.left = e.clientX + 12 + "px";
        tip.style.top = e.clientY - 28 + "px";
      } else {
        tip.style.display = "none";
      }
    };
    canvas.onmouseleave = () => (tip.style.display = "none");
  }

  function renderLineChart(canvasId, { labels = [], values = [], unit = "%" }) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const { ctx, width, height } = setupCanvas(canvas);
    ctx.clearRect(0, 0, width, height);

    if (!labels.length || !values.length) {
      drawEmpty(ctx, width, height, "Complete a quiz to track your score trend.");
      return;
    }

    const pad = { top: 22, right: 24, bottom: 44, left: 42 };
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;

    ctx.strokeStyle = "#e2e8f0";
    ctx.lineWidth = 1;
    ctx.fillStyle = "#64748b";
    ctx.font = "11px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";

    for (let i = 0; i <= 4; i++) {
      const y = pad.top + plotH - (plotH * i) / 4;
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(width - pad.right, y);
      ctx.stroke();
      ctx.fillText(i * 25 + unit, pad.left - 6, y);
    }

    const points = values.map((val, i) => {
      const x = labels.length === 1 ? pad.left + plotW / 2 : pad.left + (plotW * i) / (labels.length - 1);
      const y = pad.top + plotH - (Math.min(100, Math.max(0, Number(val))) / 100) * plotH;
      return { x, y, val: Number(val), label: labels[i] };
    });

    if (points.length > 1) {
      ctx.beginPath();
      points.forEach((p, i) => (i === 0 ? ctx.moveTo(p.x, p.y) : ctx.lineTo(p.x, p.y)));
      ctx.strokeStyle = "#6d28d9";
      ctx.lineWidth = 3;
      ctx.stroke();

      // Soft area fill
      ctx.lineTo(points[points.length - 1].x, pad.top + plotH);
      ctx.lineTo(points[0].x, pad.top + plotH);
      ctx.closePath();
      const grad = ctx.createLinearGradient(0, pad.top, 0, pad.top + plotH);
      grad.addColorStop(0, "rgba(109, 40, 217, 0.22)");
      grad.addColorStop(1, "rgba(109, 40, 217, 0.01)");
      ctx.fillStyle = grad;
      ctx.fill();
    }

    points.forEach((p) => {
      ctx.beginPath();
      ctx.arc(p.x, p.y, 5.5, 0, Math.PI * 2);
      ctx.fillStyle = "#ffffff";
      ctx.fill();
      ctx.lineWidth = 3;
      ctx.strokeStyle = "#1e3a8a";
      ctx.stroke();

      ctx.fillStyle = "#475569";
      ctx.font = "11px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "top";
      const shortLabel = p.label.length > 12 ? p.label.slice(0, 11) + "…" : p.label;
      ctx.fillText(shortLabel, p.x, pad.top + plotH + 10);
    });

    const tip = getTooltip();
    canvas.onmousemove = function (e) {
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;
      const hit = points.find((p) => Math.hypot(mx - p.x, my - p.y) <= 14);
      if (hit) {
        tip.style.display = "block";
        tip.textContent = `${hit.label}: ${hit.val}${unit}`;
        tip.style.left = e.clientX + 12 + "px";
        tip.style.top = e.clientY - 28 + "px";
      } else {
        tip.style.display = "none";
      }
    };
    canvas.onmouseleave = () => (tip.style.display = "none");
  }

  function renderDoughnutChart(canvasId, { labels = [], values = [], colors = ["#059669", "#dc2626", "#6d28d9", "#1e3a8a"] }) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const { ctx, width, height } = setupCanvas(canvas);
    ctx.clearRect(0, 0, width, height);

    const total = values.reduce((acc, v) => acc + Number(v || 0), 0);
    if (!total) {
      drawEmpty(ctx, width, height, "No attempts recorded yet.");
      return;
    }

    const cx = width * 0.36;
    const cy = height * 0.5;
    const radius = Math.min(cx - 18, height * 0.42);
    const innerR = radius * 0.58;

    let startAngle = -Math.PI / 2;
    values.forEach((v, i) => {
      const val = Number(v || 0);
      if (val <= 0) return;
      const slice = (val / total) * Math.PI * 2;
      ctx.beginPath();
      ctx.arc(cx, cy, radius, startAngle, startAngle + slice);
      ctx.arc(cx, cy, innerR, startAngle + slice, startAngle, true);
      ctx.closePath();
      ctx.fillStyle = colors[i % colors.length];
      ctx.fill();
      startAngle += slice;
    });

    // Center label
    ctx.fillStyle = "#0f172a";
    ctx.font = "700 18px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(String(total), cx, cy - 6);
    ctx.fillStyle = "#64748b";
    ctx.font = "11px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
    ctx.fillText("Total", cx, cy + 12);

    // Legend on right
    const legX = width * 0.64;
    let legY = height * 0.5 - ((labels.length - 1) * 26) / 2;
    labels.forEach((lbl, i) => {
      const val = Number(values[i] || 0);
      ctx.fillStyle = colors[i % colors.length];
      ctx.fillRect(legX, legY - 6, 12, 12);
      ctx.fillStyle = "#334155";
      ctx.font = "600 12.5px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillText(`${lbl} (${val})`, legX + 18, legY);
      legY += 26;
    });
  }

  global.QuizCharts = {
    renderBarChart,
    renderLineChart,
    renderDoughnutChart,
  };
})(window);
