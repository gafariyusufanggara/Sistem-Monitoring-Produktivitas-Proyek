/* Timeline Proyek (P1): Gantt per item dirender dari data JSON server. */
(function () {
  "use strict";

  var dataNode = document.getElementById("timelineData");
  var grid = document.getElementById("tgGrid");
  if (!dataNode || !grid) return;

  var chart;
  try {
    chart = JSON.parse(dataNode.textContent || "{}");
  } catch (error) {
    return;
  }
  if (!chart.start || !chart.end) return;

  var LABEL_WIDTH = 264;
  var ROW_HEIGHT = 42;
  var GROUP_HEIGHT = 40;
  var PX_PER_DAY = { day: 20, week: 8, month: 3.4 };
  var zoom = "week";

  var start = parseDate(chart.start);
  var end = parseDate(chart.end);
  var today = parseDate(chart.today);
  var totalDays = Math.max(1, daysBetween(start, end));
  var months = chart.months || buildMonths(start, end);

  function parseDate(value) {
    var parts = String(value).split("-");
    return new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
  }

  function daysBetween(a, b) {
    return Math.round((b - a) / 86400000);
  }

  function iso(day) {
    var month = String(day.getMonth() + 1).padStart(2, "0");
    var date = String(day.getDate()).padStart(2, "0");
    return day.getFullYear() + "-" + month + "-" + date;
  }

  function buildMonths(first, last) {
    var rows = [];
    var cursor = new Date(first.getFullYear(), first.getMonth(), 1);
    while (cursor < last) {
      var next = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 1);
      rows.push({
        label: cursor.toLocaleDateString("id-ID", { month: "short", year: "2-digit" }),
        start: iso(cursor),
        end: iso(next),
      });
      cursor = next;
    }
    return rows;
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function fmt(day) {
    return day.toLocaleDateString("id-ID", { day: "2-digit", month: "short", year: "numeric" });
  }

  function tooltip(row) {
    var parts = [];
    if (row.start && row.end) {
      parts.push(fmt(parseDate(row.start)) + " – " + fmt(parseDate(row.end)));
    } else {
      parts.push("Belum terjadwal");
    }
    if (row.duration) parts.push(row.duration + " hari kerja");
    if (row.teams && row.teams.length) parts.push(row.teams.join(", "));
    if (row.weight != null) parts.push("Bobot " + row.weight + "%");
    if (row.remaining) parts.push("Sisa " + row.remaining + " " + (row.uom || ""));
    if (row.float != null) parts.push("Float " + row.float + " hari");
    return parts.join(" · ");
  }

  function addBar(track, row, px, kind) {
    if (!row.start || !row.end) return;
    var barStart = parseDate(row.start);
    var barEnd = parseDate(row.end);
    var left = daysBetween(start, barStart) * px;
    var width = Math.max(px, (daysBetween(barStart, barEnd) + 1) * px);
    var bar = el("span", "tg-bar tg-bar-" + kind);
    if (row.critical && kind !== "baseline") bar.classList.add("is-critical");
    bar.style.left = left + "px";
    bar.style.width = width + "px";
    bar.title = tooltip(row);
    bar.setAttribute("aria-label", tooltip(row));
    track.appendChild(bar);
  }

  function render() {
    var px = PX_PER_DAY[zoom];
    var width = totalDays * px;
    grid.textContent = "";

    var head = el("div", "tg-head");
    var headLabel = el("div", "tg-label tg-label-head", "Cakupan / Item");
    headLabel.style.flex = "0 0 " + LABEL_WIDTH + "px";
    head.appendChild(headLabel);
    var axis = el("div", "tg-axis");
    axis.style.width = width + "px";
    months.forEach(function (month) {
      var from = Math.max(0, daysBetween(start, parseDate(month.start)));
      var to = Math.min(totalDays, daysBetween(start, parseDate(month.end)));
      var cell = el("span", "tg-axis-cell", month.label);
      cell.style.left = from * px + "px";
      cell.style.width = Math.max(px, (to - from) * px) + "px";
      axis.appendChild(cell);
    });
    head.appendChild(axis);
    grid.appendChild(head);

    var todayOffset = daysBetween(start, today);
    (chart.groups || []).forEach(function (group) {
      var groupRow = el("div", "tg-row tg-row-group");
      var groupLabel = el("div", "tg-label");
      groupLabel.style.flex = "0 0 " + LABEL_WIDTH + "px";
      groupLabel.style.height = GROUP_HEIGHT + "px";
      var title = el("strong", null, group.title || group.code || "Cakupan");
      groupLabel.appendChild(title);
      var metaParts = [];
      if (group.code) metaParts.push(group.code);
      if (group.weight != null) metaParts.push(group.weight + "%");
      if (metaParts.length) groupLabel.appendChild(el("span", "tg-group-weight", metaParts.join(" · ")));
      var groupTrack = el("div", "tg-track");
      groupTrack.style.width = width + "px";
      groupTrack.style.height = GROUP_HEIGHT + "px";
      addBar(groupTrack, group, px, "group");
      if (todayOffset >= 0 && todayOffset <= totalDays) {
        var groupToday = el("span", "tg-today");
        groupToday.style.left = todayOffset * px + "px";
        groupTrack.appendChild(groupToday);
      }
      groupRow.appendChild(groupLabel);
      groupRow.appendChild(groupTrack);
      grid.appendChild(groupRow);

      (group.rows || []).forEach(function (row) {
        var line = el("div", "tg-row");
        var label = el("div", "tg-label tg-label-item");
        label.style.flex = "0 0 " + LABEL_WIDTH + "px";
        label.style.height = ROW_HEIGHT + "px";
        var name = el("span", "tg-item-name", row.title);
        if (row.critical) name.appendChild(el("span", "tg-critical-badge", "Kritis"));
        label.appendChild(name);
        var meta = [];
        if (row.teams && row.teams.length) meta.push(row.teams.join(", "));
        if (row.uom) meta.push(row.remaining + " " + row.uom + " sisa");
        if (meta.length) label.appendChild(el("span", "tg-item-meta", meta.join(" · ")));
        var track = el("div", "tg-track");
        track.style.width = width + "px";
        track.style.height = ROW_HEIGHT + "px";
        addBar(track, row, px, "plan");
        addBar(track, row, px, "baseline");
        if (todayOffset >= 0 && todayOffset <= totalDays) {
          var lineNow = el("span", "tg-today");
          lineNow.style.left = todayOffset * px + "px";
          track.appendChild(lineNow);
        }
        if (!row.start || !row.end) {
          var missing = el("span", "tg-missing", row.start ? "Jadwal belum lengkap" : "Belum terjadwal");
          missing.style.left = "8px";
          track.appendChild(missing);
        }
        line.appendChild(label);
        line.appendChild(track);
        grid.appendChild(line);
      });
    });
  }

  var zoomButtons = Array.prototype.slice.call(document.querySelectorAll("[data-tg-zoom]"));
  zoomButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      var next = button.getAttribute("data-tg-zoom");
      if (!PX_PER_DAY[next] || next === zoom) return;
      zoom = next;
      zoomButtons.forEach(function (other) {
        other.setAttribute("aria-pressed", String(other === button));
      });
      render();
      var scroll = document.getElementById("tgScroll");
      if (scroll) scroll.scrollLeft = 0;
    });
  });

  render();
})();
