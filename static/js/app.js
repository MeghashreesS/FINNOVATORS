// Package A | owner: Megha
// Small helpers only: confirm dialogs, number formatting, tab highlighting.
// All real validation happens on the server.

document.addEventListener("DOMContentLoaded", function () {
  // Confirm dialogs for destructive or sensitive actions
  document.querySelectorAll("[data-confirm]").forEach(function (el) {
    el.addEventListener("click", function (event) {
      var message = el.getAttribute("data-confirm");
      if (message && !window.confirm(message)) {
        event.preventDefault();
      }
    });
  });

  // Format currency amounts marked with .js-inr
  document.querySelectorAll(".js-inr").forEach(function (el) {
    var raw = parseFloat(el.getAttribute("data-amount") || el.textContent.replace(/[^0-9.-]/g, ""));
    if (!isNaN(raw)) {
      el.textContent = "₹" + raw.toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
      });
    }
  });

  // Fallback tab highlighting based on current URL path
  var path = window.location.pathname;
  var activeTab = null;
  if (path === "/" || path === "/history") {
    activeTab = "home";
  } else if (path.startsWith("/loans") || path.startsWith("/requests") || path.startsWith("/repayments")) {
    activeTab = "loans";
  } else if (path.startsWith("/spend") || path.startsWith("/repay")) {
    activeTab = "spend";
  } else if (path.startsWith("/calendar")) {
    activeTab = "calendar";
  } else if (path.startsWith("/plan")) {
    activeTab = "plan";
  }

  if (activeTab) {
    document.querySelectorAll(".bottom-tab-bar .tab-item").forEach(function (tab) {
      if (tab.getAttribute("data-tab") === activeTab) {
        tab.classList.add("active");
      }
    });
  }
});
