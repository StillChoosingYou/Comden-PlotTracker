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
    const cancel = make("Cancel", "secondary", () => dialog.close());
    make("Yes, continue", "danger", () => {
      dialog.close();
      button.form.requestSubmit(button);
    });
    dialog.append(text, row);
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
    document.querySelectorAll(".is-busy").forEach((el) => el.classList.remove("is-busy"));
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
  const observer = new IntersectionObserver((entries) => {
    entries.filter((entry) => entry.isIntersecting).forEach((entry, index) => {
      observer.unobserve(entry.target);
      entry.target.animate(
        [{ opacity: 0, translate: "0 16px" }, { opacity: 1, translate: "0 0" }],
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
