/* Comden PlotTracker — Interactive UI helpers (progressive enhancement) */
(() => {
  const csrf = document.body.dataset.csrf || "";

  // ---- Theme toggle ----
  const themeBtn = document.getElementById("themeToggle");
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem("plottracker-theme", next); } catch (_) {}
    });
  }

  // ---- Mobile menu drawer ----
  const menuBtn = document.getElementById("menuToggle");
  const drawer = document.getElementById("mobileDrawer");
  if (menuBtn && drawer) {
    menuBtn.addEventListener("click", () => {
      const open = drawer.classList.toggle("open");
      menuBtn.setAttribute("aria-expanded", String(open));
    });
  }

  // ---- Password visibility toggle ----
  document.querySelectorAll("[data-toggle-pw]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const input = document.getElementById(btn.dataset.togglePw);
      if (!input) return;
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.textContent = show ? "Hide" : "Show";
    });
  });

  // ---- Shared QR Modal ----
  const qrModal = document.getElementById("qrModal");
  if (qrModal) {
    const titleEl = document.getElementById("qrModalTitle");
    const imgEl = document.getElementById("qrModalImg");
    const printEl = document.getElementById("qrModalPrint");
    const svgEl = document.getElementById("qrModalSvg");
    const closeBtn = document.getElementById("qrModalClose");

    document.querySelectorAll("[data-qr-code]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const code = btn.dataset.qrCode;
        const svgUrl = btn.dataset.qrSvg;
        const labelUrl = btn.dataset.qrLabel;
        titleEl.textContent = `Plot ${code} · QR Code`;
        const img = document.createElement("img");
        img.src = svgUrl;
        img.width = 210;
        img.height = 210;
        img.alt = `QR code for Plot ${code}`;
        imgEl.replaceChildren(img);
        printEl.href = labelUrl;
        svgEl.href = svgUrl;
        svgEl.download = `plot-${code}.svg`;
        qrModal.showModal();
      });
    });

    closeBtn?.addEventListener("click", () => qrModal.close());
    qrModal.addEventListener("click", (e) => {
      if (e.target === qrModal) qrModal.close();
    });
  }

  // ---- Status Board: Search, Filter, Sort, View Toggle ----
  const grid = document.getElementById("plotsGrid");
  const tableWrap = document.getElementById("plotsTable");
  if (grid && tableWrap) {
    const search = document.getElementById("plotSearch");
    const sunSel = document.getElementById("sunFilter");
    const zoneSel = document.getElementById("zoneFilter");
    const sortSel = document.getElementById("plotSort");
    const chips = document.querySelectorAll("#boardToolbar .chip[data-filter]");
    const viewBtns = document.querySelectorAll("#boardToolbar .seg button[data-view]");
    const noMatch = document.getElementById("noFilterMatch");
    const resetBtn = document.getElementById("resetFilters");

    const stateOrder = { available: 0, pending: 1, occupied: 2, maintenance: 3 };
    let activeStatus = "all";

    const applyFilters = () => {
      const q = (search?.value || "").trim().toLowerCase();
      const sun = sunSel?.value || "all";
      const zone = zoneSel?.value || "all";
      const sort = sortSel?.value || "code";

      const sortFn = (a, b) => {
        if (sort === "size-desc") return parseFloat(b.dataset.size) - parseFloat(a.dataset.size);
        if (sort === "size-asc") return parseFloat(a.dataset.size) - parseFloat(b.dataset.size);
        if (sort === "state") return (stateOrder[a.dataset.state] ?? 9) - (stateOrder[b.dataset.state] ?? 9);
        return a.dataset.code.localeCompare(b.dataset.code, undefined, { numeric: true });
      };

      const matches = (el) => {
        if (activeStatus !== "all" && el.dataset.state !== activeStatus) return false;
        if (sun !== "all" && el.dataset.sun !== sun) return false;
        if (zone !== "all" && el.dataset.zone !== zone) return false;
        if (q && !el.dataset.text.includes(q)) return false;
        return true;
      };

      const cards = Array.from(grid.children);
      cards.sort(sortFn).forEach((el) => grid.appendChild(el));
      let visible = 0;
      cards.forEach((el) => {
        const show = matches(el);
        el.classList.toggle("hidden", !show);
        if (show) visible++;
      });

      const tbody = tableWrap.querySelector("tbody");
      if (tbody) {
        const rows = Array.from(tbody.children);
        rows.sort(sortFn).forEach((el) => tbody.appendChild(el));
        rows.forEach((el) => el.classList.toggle("hidden", !matches(el)));
      }

      if (noMatch) noMatch.classList.toggle("hidden", visible > 0);
    };

    chips.forEach((chip) => {
      chip.addEventListener("click", () => {
        chips.forEach((c) => c.classList.remove("active"));
        chip.classList.add("active");
        activeStatus = chip.dataset.filter;
        applyFilters();
      });
    });

    search?.addEventListener("input", applyFilters);
    sunSel?.addEventListener("change", applyFilters);
    zoneSel?.addEventListener("change", applyFilters);
    sortSel?.addEventListener("change", applyFilters);

    resetBtn?.addEventListener("click", () => {
      if (search) search.value = "";
      if (sunSel) sunSel.value = "all";
      if (zoneSel) zoneSel.value = "all";
      activeStatus = "all";
      chips.forEach((c) => c.classList.toggle("active", c.dataset.filter === "all"));
      applyFilters();
    });

    viewBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        viewBtns.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const isTable = btn.dataset.view === "table";
        grid.classList.toggle("hidden", isTable);
        tableWrap.classList.toggle("hidden", !isTable);
      });
    });
  }

  // ---- Interactive Garden Map Drag-and-Drop Editor (Admin) ----
  const mapBoard = document.getElementById("mapBoard");
  const toggleEdit = document.getElementById("toggleMapEdit");
  const saveBtn = document.getElementById("saveMapLayout");
  const mapStatus = document.getElementById("mapSaveStatus");
  const mapHint = document.getElementById("mapHint");
  if (mapBoard && toggleEdit && saveBtn) {
    let editing = false;
    let dragged = null;

    toggleEdit.addEventListener("click", () => {
      editing = !editing;
      mapBoard.classList.toggle("map-editing", editing);
      saveBtn.classList.toggle("hidden", !editing);
      toggleEdit.textContent = editing ? "Done editing" : "Edit layout";
      if (mapHint) {
        mapHint.textContent = editing
          ? "Drag any plot card into another grid cell, then click Save layout."
          : "Click any bed to view details, request dates, or inspect its QR label.";
      }
      mapBoard.querySelectorAll(".map-plot").forEach((el) => {
        el.draggable = editing;
      });
    });

    mapBoard.addEventListener("click", (e) => {
      if (editing && e.target.closest(".map-plot")) {
        e.preventDefault();
      }
    });

    mapBoard.addEventListener("dragstart", (e) => {
      if (!editing) return;
      const plot = e.target.closest(".map-plot");
      if (!plot) return;
      dragged = plot;
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", plot.dataset.plotId);
      setTimeout(() => { plot.style.opacity = "0.5"; }, 0);
    });

    mapBoard.addEventListener("dragend", () => {
      if (dragged) dragged.style.opacity = "";
      dragged = null;
      mapBoard.querySelectorAll(".map-cell.drag-over").forEach((c) => c.classList.remove("drag-over"));
    });

    mapBoard.querySelectorAll(".map-cell").forEach((cell) => {
      cell.addEventListener("dragover", (e) => {
        if (!editing || !dragged) return;
        e.preventDefault();
        cell.classList.add("drag-over");
      });
      cell.addEventListener("dragleave", () => cell.classList.remove("drag-over"));
      cell.addEventListener("drop", (e) => {
        if (!editing || !dragged) return;
        e.preventDefault();
        cell.classList.remove("drag-over");
        const existing = cell.querySelector(".map-plot");
        const originCell = dragged.closest(".map-cell");
        if (existing && existing !== dragged && originCell) {
          originCell.insertBefore(existing, originCell.querySelector(".map-coord"));
        }
        cell.insertBefore(dragged, cell.querySelector(".map-coord"));
        if (mapStatus) mapStatus.textContent = "Unsaved changes — click Save layout to persist.";
      });
    });

    saveBtn.addEventListener("click", async () => {
      const positions = [];
      mapBoard.querySelectorAll(".map-cell").forEach((cell) => {
        const plot = cell.querySelector(".map-plot");
        if (plot) {
          positions.push({
            plot_id: Number(plot.dataset.plotId),
            row_pos: Number(cell.dataset.row),
            col_pos: Number(cell.dataset.col),
          });
        }
      });
      saveBtn.disabled = true;
      try {
        const res = await fetch(mapBoard.dataset.saveUrl, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
          body: JSON.stringify({ positions }),
        });
        const data = await res.json();
        if (mapStatus) {
          mapStatus.textContent = data.ok
            ? `Saved layout for ${data.updated} plot(s).`
            : "Could not save layout.";
        }
      } catch (_) {
        if (mapStatus) mapStatus.textContent = "Network error while saving layout.";
      } finally {
        saveBtn.disabled = false;
      }
    });
  }

  // ---- Harvest Date Calculator (Crop Advisor page) ----
  const calcGroup = document.getElementById("calcGroup");
  const calcDate = document.getElementById("calcDate");
  const calcOut = document.getElementById("calcOutput");
  if (calcGroup && calcDate && calcOut) {
    const updateCalc = () => {
      const opt = calcGroup.selectedOptions[0];
      if (!opt || !calcDate.value) return;
      const minD = parseInt(opt.dataset.min, 10);
      const maxD = parseInt(opt.dataset.max, 10);
      const base = new Date(calcDate.value + "T00:00:00");
      if (Number.isNaN(base.getTime())) return;
      const addDays = (d, n) => {
        const copy = new Date(d);
        copy.setDate(copy.getDate() + n);
        return copy.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
      };
      calcOut.textContent = `${addDays(base, minD)} – ${addDays(base, maxD)}`;
    };
    calcGroup.addEventListener("change", updateCalc);
    calcDate.addEventListener("change", updateCalc);
    updateCalc();
  }

  // ---- Quick Waitlist form action updater ----
  const wlSelect = document.getElementById("waitlistPlotSelect");
  const wlForm = document.getElementById("quickWaitlistForm");
  if (wlSelect && wlForm) {
    const syncAction = () => {
      wlForm.action = wlForm.dataset.actionTemplate.replace("__ID__", wlSelect.value);
    };
    wlSelect.addEventListener("change", syncAction);
    syncAction();
  }
})();
