/* Interactive tutorial: a spotlight, an animated hand and a short explanation.
   Shows once per page after each login (once per visit for visitors); "?" replays it. */
(() => {
  const { page, tourUser, tourLogin, role } = document.body.dataset;
  const main = document.getElementById("main");
  if (!main || !page) return;
  const admin = role === "admin";

  const menu = [".nav-links", "#menuToggle"];
  const nav = [menu, "Your menu", "Every part of the system is one tap away here."];

  const PAGES = {
    "client.home": !tourUser || admin ? [
      [".page-head h1", "Welcome to the garden", "This quick tour shows you around."],
      [".page-head .btn-lg:not(.secondary)", "Create an account", "New here? Start with your name, email and a password."],
      [".page-head .btn-lg.secondary", "Log in", "Already registered? Sign in here."],
      [".page-head form", "Signed in as admin", "Log out first to use the client site in this browser."],
      [".kpi-grid", "Free plots", "How many plots you could request right now."],
      [".ticker", "Today's wisdom", "A new gardening quote every day. Hover to pause it."],
    ] : [
      nav,
      [".ticker", "Today's wisdom", "A new gardening quote every day. Hover to pause it."],
      [".kpi-grid", "Your summary", "Your plots, crops, waitlist places and open reports."],
      [".two-col-even > div:first-child", "Your plots", "Requests and active plots appear here. Open one to record plantings."],
      [".two-col-even > div:last-child", "Available plots", "Pick a free plot and press Request."],
      [".page-head .btn.secondary", "Need help?", "Report broken equipment, pests or a plot dispute."],
    ],
    "plots.board": [
      admin && nav,
      [".kpi-grid", "At a glance", "Totals for available, pending and occupied plots."],
      ["#boardToolbar", "Search and filter", "Find plots by code, sun, zone or status."],
      ["#plotsGrid .plot-card", "A plot", "The badge shows its status. Open it for details."],
      ["#adminTools", "Plot tools", "Add one plot or many at once."],
    ],
    "plots.detail": [
      [".two-col form[action$='/apply']", "Request this plot", "Choose your dates and send the request for approval."],
      ["form[action$='/approve']", "Approve or reject", "Decide on waiting requests. Overlapping dates are blocked."],
      [".two-col h2", "Assignments", "Requests and assignments for this plot."],
      [".two-col > div:first-child", "Planting log", "Plantings, harvests and reports for this plot are recorded here."],
      [".two-col > div:last-child", "Tools", "Crop rotation advice, waitlist and more."],
    ],
    "tools.garden_map": [
      ["#mapBoard", "Garden map", "Each square is a plot, coloured by status. Tap one to open it."],
      ["#toggleMapEdit", "Edit the layout", "Drag plots to new places, then save."],
    ],
    "tools.crops_guide": [
      [".page-head", "Crop advisor", "Rotate crop families to keep the soil healthy."],
      ["#harvestCalc", "Harvest estimator", "Pick a crop group and planting date to see when to harvest."],
    ],
    "tools.waitlist_view": [
      [".two-col > :first-child", "Waitlist", admin ? "Offer a freed plot to the next person in line." : "Your place in each queue."],
      ["#quickWaitlistForm", "Join a queue", "Choose a busy plot and wait for your turn."],
    ],
    "tools.tickets_view": [
      ["form[action$='/tickets']", "Report a problem", "Describe the issue and send it to the garden team."],
      [".two-col > :first-child", "Tickets", admin ? "Update each ticket as you work on it." : "Follow the progress of your reports."],
    ],
    "tools.reminders_view": [
      ["form[action$='/reminders']", "Add a reminder", "Set a date for watering, weeding or harvesting."],
      [".two-col > :first-child", "Your reminders", "Tick them off. Harvest dates appear automatically."],
    ],
    "tools.admin_hub": [
      nav,
      [".kpi-grid", "Today's numbers", "Pending requests, open tickets, crops and members."],
      ["main .card-flush, main .card-alt", "Approvals", "Approve or reject plot requests here."],
      [".two-col-even", "Activity", "Open tickets and the latest actions."],
      [".page-head a[href$='/admin/client-link']", "Client link", "Share your gardeners' site by link or QR code."],
    ],
    "tools.reports_view": [
      [".kpi-grid", "Key figures", "How well the garden is being used."],
      [".two-col-even", "Charts", "Plot status, planting activity and crops."],
      ["a[href*='/reports/export']", "Export", "Download the records as CSV files."],
    ],
    "tools.audit_view": [[".card-flush", "Audit trail", "Who did what, and when."]],
    "tools.users_view": [[".card-flush", "Members", "See everyone and change their role."]],
    "client.link_page": [
      ["#clientLink", "Client address", "The link gardeners use to reach their site."],
      ["#copyLink", "Copy it", "Then paste it into a message."],
      [".qr-box", "QR code", "Print it and post it at the garden."],
    ],
    "auth.security": [
      ["#curPw", "Change password", "Enter your current password, then a new one."],
      [".card-flush", "Recent activity", "Check for sign-ins you do not recognise."],
    ],
    "plots.help_page": [["main .card", "Help", "How plots, colours, problems and privacy work."]],
  };

  const visible = (el) => el && el.getClientRects().length > 0;
  const find = (selector) => [selector].flat().map((s) => document.querySelector(s)).find(visible);
  const steps = () => (PAGES[page] || []).filter(Boolean).filter(([selector]) => find(selector));
  if (!steps().length) return;

  // Visitors: once per visit. Members: once per page after each login.
  const guest = !tourUser;
  const store = () => (guest ? window.sessionStorage : window.localStorage);
  const seenKey = `tour:${tourUser || "guest"}:${tourLogin || ""}:${page}`;
  const offKey = `tour-off:${tourUser || "guest"}`;
  const read = (area, key) => { try { return area().getItem(key); } catch (e) { return "unavailable"; } };
  const write = (area, key) => { try { area().setItem(key, "1"); } catch (e) { /* optional */ } };

  const HAND = '<svg viewBox="0 0 48 56" width="48" height="56"><g id="h">' +
    '<rect x="17" y="3" width="10" height="34" rx="5"/><rect x="25" y="21" width="8" height="18" rx="4"/>' +
    '<rect x="32" y="24" width="8" height="17" rx="4"/><rect x="6" y="26" width="9" height="18" rx="4.5" transform="rotate(-35 10.5 35)"/>' +
    '<rect x="13" y="29" width="27" height="23" rx="11"/></g></svg>';

  function start() {
    const list = steps();
    if (!list.length || document.querySelector("dialog[open]")) return;
    let index = 0;

    const tour = document.createElement("dialog");
    tour.className = "tour no-print";
    tour.setAttribute("aria-labelledby", "tourTitle");
    tour.innerHTML =
      '<div class="tour-spot"></div><div class="tour-hand" aria-hidden="true"><span class="tour-tap"></span><span class="tour-finger">' +
      HAND + '</span></div><div class="tour-card"><p class="tour-count"></p><h2 id="tourTitle"></h2><p class="tour-text"></p>' +
      '<div class="tour-buttons"><button type="button" data-skip class="secondary btn-sm">Skip</button>' +
      '<button type="button" data-back class="secondary btn-sm">Back</button><button type="button" data-next class="btn-sm"></button></div>' +
      '<button type="button" data-off class="tour-off">Don\'t show tutorials again</button></div>';
    // Draw the hand twice: a dark outline underneath, a light fill on top.
    const art = tour.querySelector("#h");
    const fill = art.cloneNode(true);
    art.removeAttribute("id");
    fill.removeAttribute("id");
    art.setAttribute("class", "tour-outline");
    fill.setAttribute("class", "tour-skin");
    art.parentNode.append(fill);

    const get = (s) => tour.querySelector(s);
    const [spot, hand, card] = [get(".tour-spot"), get(".tour-hand"), get(".tour-card")];

    function place() {
      const target = find(list[index][0]);
      if (!target) return;
      const vw = document.documentElement.clientWidth;
      const vh = window.innerHeight;
      const r = target.getBoundingClientRect();
      const top = Math.max(6, r.top - 6);
      const left = Math.max(6, r.left - 6);
      const width = Math.min(vw - 6, r.right + 6) - left;
      const height = Math.max(24, Math.min(vh - 6, r.bottom + 6) - top);
      Object.assign(spot.style, { top: `${top}px`, left: `${left}px`, width: `${width}px`, height: `${height}px` });

      // The hand points up from below the target, or down from above it.
      let x = Math.min(vw - 44, Math.max(4, left + Math.min(width / 2, 220) - 22));
      const ch = card.offsetHeight;
      const below = top + height;
      const down = below + 56 > vh - 8 && top > 64;
      let y = down ? top - 56 : below - 8;
      let cardTop;
      if (below + 56 + ch < vh - 8) cardTop = below + 56;
      else if (top - ch - 60 > 8) cardTop = top - ch - (down ? 60 : 10);
      else {
        // A tall target: dock the card and keep the hand just outside it.
        cardTop = vh - ch - 10;
        y = Math.min(top + 8, cardTop - 60);
        x = Math.max(4, left + width - 64); // clear of the headings on the left
      }
      hand.classList.toggle("is-down", down && y < top);
      Object.assign(hand.style, { top: `${Math.max(2, y)}px`, left: `${x}px` });
      const cw = card.offsetWidth;
      Object.assign(card.style, { top: `${Math.max(8, cardTop)}px`, left: `${Math.min(vw - cw - 10, Math.max(10, left))}px` });
    }

    function show() {
      const [selector, title, text] = list[index];
      get(".tour-count").textContent = `Step ${index + 1} of ${list.length}`;
      get("#tourTitle").textContent = title;
      get(".tour-text").textContent = text;
      get("[data-back]").hidden = index === 0;
      get("[data-next]").textContent = index === list.length - 1 ? "Done" : "Next";
      const target = find(selector);
      const tall = target.getBoundingClientRect().height > window.innerHeight * 0.5;
      target.scrollIntoView({ block: tall ? "start" : "center", behavior: "instant" });
      if (tall) window.scrollBy({ top: -90, behavior: "instant" });
      card.classList.remove("tour-in");
      void card.offsetWidth;
      card.classList.add("tour-in");
      place();
      setTimeout(place, 480); // again once entrance animations have settled
      get("[data-next]").focus({ preventScroll: true });
    }

    const move = (by) => {
      if (index + by >= list.length) tour.close();
      else { index = Math.max(0, index + by); show(); }
    };
    get("[data-next]").addEventListener("click", () => move(1));
    get("[data-back]").addEventListener("click", () => move(-1));
    get("[data-skip]").addEventListener("click", () => tour.close());
    get("[data-off]").addEventListener("click", () => { write(() => window.localStorage, offKey); tour.close(); });
    tour.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight") move(1);
      if (e.key === "ArrowLeft") move(-1);
    });
    window.addEventListener("resize", place);
    tour.addEventListener("close", () => { window.removeEventListener("resize", place); tour.remove(); });

    document.body.append(tour);
    tour.showModal();
    show();
  }

  const replay = document.createElement("button");
  replay.type = "button";
  replay.className = "tour-replay no-print";
  replay.textContent = "?";
  replay.title = "Show the tutorial for this page";
  replay.setAttribute("aria-label", replay.title);
  replay.addEventListener("click", start);
  document.body.append(replay);

  // Not on the signed-out pages of members-only features, and never twice.
  if (read(() => window.localStorage, offKey) || read(store, seenKey)) return;
  const auto = () => {
    if (document.querySelector("dialog[open]")) return;
    write(store, seenKey);
    start();
  };
  const popup = document.querySelector(".welcome-pop");
  if (popup) popup.addEventListener("close", () => setTimeout(auto, 250));
  else setTimeout(auto, 700);
})();
