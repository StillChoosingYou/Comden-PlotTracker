/* Motion layer (progressive enhancement): pages work the same without it. */
(() => {
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const main = document.getElementById("main");

  // Did live.js just reload this page? Then show a small note, not a full entrance.
  let refreshed = false;
  try {
    refreshed = sessionStorage.getItem("live-refreshed") === location.pathname;
    sessionStorage.removeItem("live-refreshed");
  } catch (e) { /* storage unavailable */ }
  if (refreshed) {
    document.documentElement.classList.add("live-refreshed");
    const note = document.createElement("div");
    note.className = "live-toast";
    note.setAttribute("role", "status");
    note.textContent = "Updated just now";
    document.body.append(note);
    setTimeout(() => note.remove(), 2400);
  }

  // Close a pop-up with its fade-out.
  function dismiss(dialog) {
    if (still) { dialog.close(); return; }
    dialog.classList.add("is-closing");
    setTimeout(() => dialog.close(), 200);
  }

  // Back-to-top button that fades in once the page is scrolled.
  const top = document.createElement("button");
  top.type = "button";
  top.className = "to-top no-print";
  top.setAttribute("aria-label", "Back to top");
  top.textContent = "↑";
  top.addEventListener("click", () => window.scrollTo({ top: 0, behavior: still ? "auto" : "smooth" }));
  document.body.append(top);
  const showTop = () => top.classList.toggle("is-shown", window.scrollY > 400);
  window.addEventListener("scroll", showTop, { passive: true });
  showTop();

  // A welcome pop-up with today's quote, once a day, on My Garden.
  const home = document.querySelector("[data-welcome]");
  if (home && !refreshed) {
    const today = new Date().toDateString();
    let seen = true;  // without storage, do not nag on every visit
    try {
      seen = localStorage.getItem("welcome-day") === today;
      localStorage.setItem("welcome-day", today);
    } catch (e) { /* optional */ }
    const quote = document.querySelector(".ticker-text");
    if (!seen && quote) {
      const pop = document.createElement("dialog");
      pop.className = "welcome-pop";
      pop.innerHTML = '<div class="pop-icon" aria-hidden="true">🌱</div><h2></h2><p></p><button type="button">Start gardening</button>';
      pop.querySelector("h2").textContent = `Welcome, ${home.dataset.welcome}!`;
      pop.querySelector("p").textContent = quote.textContent.trim();
      pop.querySelector("button").addEventListener("click", () => dismiss(pop));
      pop.addEventListener("cancel", (event) => { event.preventDefault(); dismiss(pop); });
      pop.addEventListener("close", () => pop.remove());
      document.body.append(pop);
      pop.showModal();
    }
  }

  // Map plots arrive one after another.
  document.querySelectorAll(".map-plot").forEach((plot, i) => {
    plot.style.setProperty("--i", Math.min(i, 24));
    // Once shown, stop animating so dragging and hovering behave normally.
    plot.addEventListener("animationend", () => { plot.style.animation = "none"; }, { once: true });
  });

  // Confirmation dialog for destructive buttons.
  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-confirm]");
    if (!button) return;
    event.preventDefault();
    const dialog = document.createElement("dialog");
    dialog.className = "confirm-dialog";
    const text = document.createElement("p");
    text.textContent = button.dataset.confirm;
    const row = document.createElement("div");
    row.className = "row";
    const make = (label, className, action) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = className;
      b.textContent = label;
      b.addEventListener("click", action);
      row.append(b);
      return b;
    };
    const cancel = make("Cancel", "secondary", () => dismiss(dialog));
    make("Yes, continue", "danger", () => {
      dismiss(dialog);
      // Let the affected row or card fade away before the form is sent.
      const item = button.closest("tr, .card");
      if (!still) item?.classList.add("is-removing");
      setTimeout(() => button.form.requestSubmit(button), still ? 0 : 320);
    });
    dialog.append(text, row);
    dialog.addEventListener("cancel", (event) => { event.preventDefault(); dismiss(dialog); });
    dialog.addEventListener("close", () => dialog.remove());
    document.body.append(dialog);
    dialog.showModal();
    cancel.focus();
  });

  // Show that a form is being sent. Buttons stay enabled so their values are sent.
  document.addEventListener("submit", (event) => {
    if (event.defaultPrevented || event.target.hasAttribute("data-loading-text")) return;
    const button = event.submitter;
    button?.classList.add("is-busy");
    setTimeout(() => button?.classList.remove("is-busy"), 8000); // downloads never leave the page
  });
  window.addEventListener("pageshow", () => {
    document.querySelectorAll(".is-busy, .is-removing").forEach((el) => el.classList.remove("is-busy", "is-removing"));
  });

  if (still) return;

  // Ripple from where the button was pressed.
  document.addEventListener("pointerdown", (event) => {
    const button = event.target.closest("button, .btn");
    if (!button || button.disabled) return;
    const box = button.getBoundingClientRect();
    const size = Math.max(box.width, box.height) * 2;
    const ripple = document.createElement("span");
    ripple.className = "ripple";
    ripple.style.width = ripple.style.height = `${size}px`;
    ripple.style.left = `${event.clientX - box.left - size / 2}px`;
    ripple.style.top = `${event.clientY - box.top - size / 2}px`;
    button.append(ripple);
    setTimeout(() => ripple.remove(), 600);
  });

  // Shake fields the browser rejects.
  document.addEventListener("invalid", (event) => {
    event.target.classList.remove("is-shake");
    void event.target.offsetWidth;
    event.target.classList.add("is-shake");
  }, true);

  if (!main || refreshed || !("IntersectionObserver" in window)) return;

  // Cards, rows and sections rise into view as you reach them.
  const skip = ".kpi, .plot-card, .crop-card, .cycle-step, .qr-label-card, [data-reveal]";
  const targets = [...main.querySelectorAll(".card, .section-head, tbody tr, .two-col-even > div")]
    .filter((el) => !el.matches(skip) && !el.closest("[data-reveal], dialog, .two-col-even .card"));
  const fromSide = (el) => {
    if (!el.matches(".two-col-even > div") || window.innerWidth < 900) return "0 16px";
    return el.previousElementSibling ? "32px 0" : "-32px 0";
  };
  const observer = new IntersectionObserver((entries) => {
    entries.filter((entry) => entry.isIntersecting).forEach((entry, index) => {
      observer.unobserve(entry.target);
      entry.target.animate(
        [{ opacity: 0, translate: fromSide(entry.target) }, { opacity: 1, translate: "0 0" }],
        { duration: 420, delay: Math.min(index, 8) * 55, easing: "cubic-bezier(0.22, 1, 0.36, 1)", fill: "backwards" },
      );
    });
  }, { threshold: 0.05 });
  targets.forEach((el) => observer.observe(el));

  // Count up summary numbers that app.js does not already handle.
  main.querySelectorAll(".kpi-val:not([data-count])").forEach((el) => {
    const text = el.textContent.trim();
    if (!/^\d+$/.test(text) || text === "0") return;
    const target = Number(text);
    const start = performance.now();
    const tick = (now) => {
      const t = Math.min(1, (now - start) / 620);
      el.textContent = String(Math.round(target * (1 - (1 - t) ** 3)));
      if (t < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
})();
