/* Community Garden Plot Tracker — Interactive UI & Motion helpers (progressive enhancement) */
(() => {
  const csrf = document.body.dataset.csrf || "";
  const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

  // ---- Helper: smooth modal close ----
  const closeDialogSmooth = (dialog) => {
    if (!dialog || !dialog.open) return;
    if (reducedMotion) {
      dialog.close();
      return;
    }
    dialog.classList.add("is-closing");
    setTimeout(() => {
      dialog.classList.remove("is-closing");
      if (dialog.open) dialog.close();
    }, 200);
  };

  // ---- Route progress bar ----
  const progressBar = document.getElementById("routeProgress");
  const startProgress = () => {
    if (!progressBar || reducedMotion) return;
    progressBar.classList.remove("is-done");
    progressBar.classList.add("is-loading");
  };
  document.addEventListener("click", (e) => {
    if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    const link = e.target.closest("a[href]");
    if (!link || link.target === "_blank" || link.hasAttribute("download")) return;
    if (link.hasAttribute("data-open-login")) return;
    const href = link.getAttribute("href") || "";
    if (href.startsWith("#") || href.startsWith("mailto:") || href.startsWith("javascript:")) return;
    try {
      const url = new URL(link.href, window.location.origin);
      if (url.origin === window.location.origin && url.href !== window.location.href) {
        startProgress();
      }
    } catch (_) {}
  });
  window.addEventListener("pageshow", () => {
    if (!progressBar) return;
    progressBar.classList.remove("is-loading");
    progressBar.classList.remove("is-done");
  });

  // ---- Tell screen readers which page is current ----
  document.querySelectorAll(".nav-link.active").forEach((a) => a.setAttribute("aria-current", "page"));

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

  // ---- Flash toast auto-dismiss (pause on hover) ----
  document.querySelectorAll("[data-toast]").forEach((toast) => {
    let remaining = 6000;
    let timerId = null;
    let startedAt = Date.now();
    const isError = toast.classList.contains("error");

    const dismiss = () => {
      if (toast.classList.contains("is-leaving")) return;
      if (timerId) clearTimeout(timerId);
      if (reducedMotion) {
        toast.remove();
        return;
      }
      toast.classList.add("is-leaving");
      setTimeout(() => toast.remove(), 220);
    };

    toast.querySelector(".flash-close")?.addEventListener("click", dismiss);

    // Keep error toasts visible until dismissed manually for readability
    if (!isError) {
      const start = () => {
        startedAt = Date.now();
        timerId = setTimeout(dismiss, remaining);
      };
      toast.addEventListener("mouseenter", () => {
        if (timerId) {
          clearTimeout(timerId);
          remaining = Math.max(800, remaining - (Date.now() - startedAt));
        }
      });
      toast.addEventListener("mouseleave", start);
      start();
    } else {
      const timerEl = toast.querySelector(".flash-timer");
      if (timerEl) timerEl.remove();
    }
  });

  // ---- Password visibility toggle ----
  document.querySelectorAll("[data-toggle-pw]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const input = document.getElementById(btn.dataset.togglePw);
      if (!input) return;
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.textContent = show ? "Hide" : "Show";
      btn.setAttribute("aria-pressed", String(show));
    });
  });

  // ---- Password strength meter ----
  document.querySelectorAll("[data-strength-input]").forEach((input) => {
    const meter = document.getElementById(input.dataset.strengthInput);
    if (!meter) return;
    const bar = meter.querySelector(".pw-strength-track > span");
    const label = meter.querySelector(".pw-strength-label");
    const checks = {
      len: meter.querySelector('[data-check="len"]'),
      case: meter.querySelector('[data-check="case"]'),
      num: meter.querySelector('[data-check="num"]'),
      sym: meter.querySelector('[data-check="sym"]'),
    };
    const update = () => {
      const v = input.value || "";
      const hasLen = v.length >= 8;
      const hasCase = /[a-z]/.test(v) && /[A-Z]/.test(v);
      const hasNum = /\d/.test(v);
      const hasSym = /[^A-Za-z0-9]/.test(v);
      const score = (hasLen ? 1 : 0) + (hasCase ? 1 : 0) + (hasNum ? 1 : 0) + (hasSym ? 1 : 0);

      checks.len?.classList.toggle("ok", hasLen);
      checks.case?.classList.toggle("ok", hasCase);
      checks.num?.classList.toggle("ok", hasNum);
      checks.sym?.classList.toggle("ok", hasSym);

      const states = [
        { w: "0%", c: "var(--danger)", t: "Minimum 8 characters" },
        { w: "25%", c: "var(--danger)", t: "Weak password" },
        { w: "50%", c: "var(--pending)", t: "Fair password" },
        { w: "75%", c: "var(--occupied)", t: "Good password" },
        { w: "100%", c: "var(--avail)", t: "Strong password" },
      ];
      const st = v ? states[score] : states[0];
      if (bar) {
        bar.style.width = st.w;
        bar.style.backgroundColor = st.c;
      }
      if (label) label.textContent = st.t;
    };
    input.addEventListener("input", update);
    update();
  });

  // ---- Form submit loading spinner (prevents double submits) ----
  document.querySelectorAll("form[data-loading-text]").forEach((form) => {
    form.addEventListener("submit", () => {
      if (!form.checkValidity()) return;
      const btn = form.querySelector('button[type="submit"], button:not([type])');
      if (!btn || btn.disabled) return;
      startProgress();
      btn.disabled = true;
      const spinner = document.createElement("span");
      spinner.className = "btn-spinner";
      spinner.setAttribute("aria-hidden", "true");
      btn.replaceChildren(spinner, document.createTextNode(" " + form.dataset.loadingText));
    });
  });

  // ---- Scroll reveal animations ----
  const revealTargets = document.querySelectorAll("[data-reveal]");
  if (revealTargets.length) {
    if (reducedMotion || !("IntersectionObserver" in window)) {
      revealTargets.forEach((el) => el.classList.add("is-in"));
    } else {
      const io = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              entry.target.classList.add("is-in");
              io.unobserve(entry.target);
            }
          });
        },
        { threshold: 0.08, rootMargin: "0px 0px -24px 0px" }
      );
      revealTargets.forEach((el) => io.observe(el));
    }
  }

  // ---- Animated KPI count-up numbers ----
  const countEls = document.querySelectorAll("[data-count]");
  if (countEls.length && !reducedMotion) {
    countEls.forEach((el) => {
      const target = parseFloat(el.dataset.count);
      if (!Number.isFinite(target) || target === 0) return;
      const decimals = parseInt(el.dataset.decimals || "0", 10);
      const suffix = el.dataset.suffix || "";
      const duration = 620;
      const startTime = performance.now();
      const tick = (now) => {
        const t = Math.min(1, (now - startTime) / duration);
        const eased = 1 - Math.pow(1 - t, 3);
        const val = target * eased;
        el.textContent = (decimals ? val.toFixed(decimals) : String(Math.round(val))) + suffix;
        if (t < 1) {
          requestAnimationFrame(tick);
        } else {
          el.textContent = (decimals ? target.toFixed(decimals) : String(Math.round(target))) + suffix;
        }
      };
      requestAnimationFrame(tick);
    });
  }

  // ---- Quick Security Login Modal ----
  const loginModal = document.getElementById("loginModal");
  if (loginModal) {
    const closeLogin = document.getElementById("loginModalClose");
    document.querySelectorAll("[data-open-login]").forEach((trigger) => {
      trigger.addEventListener("click", (e) => {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
        e.preventDefault();
        loginModal.showModal();
        loginModal.querySelector('input[name="email"]')?.focus();
      });
    });
    closeLogin?.addEventListener("click", () => closeDialogSmooth(loginModal));
    loginModal.addEventListener("click", (e) => {
      if (e.target === loginModal) closeDialogSmooth(loginModal);
    });
    loginModal.addEventListener("cancel", (e) => {
      e.preventDefault();
      closeDialogSmooth(loginModal);
    });
  }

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

    closeBtn?.addEventListener("click", () => closeDialogSmooth(qrModal));
    qrModal.addEventListener("click", (e) => {
      if (e.target === qrModal) closeDialogSmooth(qrModal);
    });
    qrModal.addEventListener("cancel", (e) => {
      e.preventDefault();
      closeDialogSmooth(qrModal);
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

    const applyFilters = (animate = true) => {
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
        if (show) {
          visible++;
          if (animate && !reducedMotion) {
            el.classList.remove("is-filtered-in");
            void el.offsetWidth;
            el.classList.add("is-filtered-in");
          }
        }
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
        applyFilters(true);
      });
    });

    search?.addEventListener("input", () => applyFilters(false));
    sunSel?.addEventListener("change", () => applyFilters(true));
    zoneSel?.addEventListener("change", () => applyFilters(true));
    sortSel?.addEventListener("change", () => applyFilters(true));

    resetBtn?.addEventListener("click", () => {
      if (search) search.value = "";
      if (sunSel) sunSel.value = "all";
      if (zoneSel) zoneSel.value = "all";
      activeStatus = "all";
      chips.forEach((c) => c.classList.toggle("active", c.dataset.filter === "all"));
      applyFilters(true);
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
      setTimeout(() => { plot.classList.add("is-dragging"); }, 0);
    });

    mapBoard.addEventListener("dragend", () => {
      if (dragged) dragged.classList.remove("is-dragging");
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
          if (!reducedMotion) {
            mapStatus.classList.remove("calc-pop");
            void mapStatus.offsetWidth;
            mapStatus.classList.add("calc-pop");
          }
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
      if (!reducedMotion) {
        calcOut.classList.remove("calc-pop");
        void calcOut.offsetWidth;
        calcOut.classList.add("calc-pop");
      }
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
