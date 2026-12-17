/* Progres Harian (P2): saring pilihan tim sesuai alokasi item terpilih. */
(function () {
  "use strict";

  var itemSelect = document.getElementById("dpItem");
  var teamSelect = document.getElementById("dpTeam");
  var qtyInput = document.getElementById("dpQty");
  if (!itemSelect || !teamSelect) return;

  var options = Array.prototype.slice.call(teamSelect.options);

  function syncTeams() {
    var selected = itemSelect.options[itemSelect.selectedIndex];
    if (!selected) return;
    var allowed = (selected.getAttribute("data-teams") || "")
      .split(",")
      .filter(Boolean);
    options.forEach(function (option) {
      var keep = allowed.indexOf(option.value) !== -1;
      option.hidden = !keep;
      option.disabled = !keep;
    });
    var current = teamSelect.selectedOptions[0];
    if (!current || current.disabled) {
      var first = options.find(function (option) {
        return !option.disabled;
      });
      if (first) teamSelect.value = first.value;
    }
    var remaining = Number(selected.getAttribute("data-remaining") || 0) / 1000;
    if (qtyInput && remaining > 0) {
      qtyInput.max = String(remaining);
      qtyInput.setAttribute(
        "aria-describedby",
        "dpQtyHint"
      );
    }
  }

  itemSelect.addEventListener("change", syncTeams);
  syncTeams();

  if (qtyInput && !document.getElementById("dpQtyHint")) {
    var hint = document.createElement("span");
    hint.id = "dpQtyHint";
    hint.className = "field-help";
    hint.textContent = "Maksimal sesuai sisa item terpilih.";
    qtyInput.insertAdjacentElement("afterend", hint);
  }
})();
