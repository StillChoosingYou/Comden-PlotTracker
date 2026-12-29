/* Real-time updates: refresh the page when the garden data changes. */
(() => {
  const current = document.body.dataset.live;
  if (!current) return;
  const EVERY = 8000;
  let banner = null;

  // True when a refresh would throw away something the person is doing.
  function busy() {
    const main = document.getElementById("main");
    const active = document.activeElement;
    if (active && active.matches("input, textarea, select")) return true;
    if (document.querySelector("dialog[open]") || main.querySelector("details[open]")) return true;
    const save = document.getElementById("saveMapLayout");
    if (save && !save.classList.contains("hidden")) return true;
    if (main.querySelector(".chip.active:not([data-filter='all'])")) return true;
    return [...document.querySelectorAll("input, textarea, select")].some((field) => {
      if (field.type === "hidden") return false;
      if (field.type === "checkbox" || field.type === "radio") return field.checked !== field.defaultChecked;
      if (field.tagName === "SELECT") {
        const initial = [...field.options].findIndex((option) => option.defaultSelected);
        return field.selectedIndex !== Math.max(initial, 0);
      }
      return field.value !== field.defaultValue;
    });
  }

  const refresh = () => {
    try { sessionStorage.setItem("live-refreshed", location.pathname); } catch (e) { /* optional */ }
    location.replace(location.href);
  };

  function offerRefresh() {
    if (banner) return;
    banner = document.createElement("div");
    banner.className = "live-banner no-print";
    banner.setAttribute("role", "status");
    banner.append("New updates are available. ");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn-sm";
    button.textContent = "Refresh";
    button.addEventListener("click", refresh);
    banner.append(button);
    document.body.append(banner);
  }

  async function check() {
    if (document.hidden) return;
    try {
      const response = await fetch("/live/version", { cache: "no-store" });
      if (!response.ok) return;
      const { version } = await response.json();
      if (version === current) return;
      if (busy()) offerRefresh();
      else refresh();
    } catch (e) {
      /* offline: try again next time */
    }
  }

  setInterval(check, EVERY);
  document.addEventListener("visibilitychange", check);
})();
