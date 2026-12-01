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


// PIN confirmation modal for sensitive money actions (.js-pin-form)
document.addEventListener("DOMContentLoaded", function () {
  var modalEl = document.getElementById("pinConfirmModal");
  var modalForm = document.getElementById("pinConfirmForm");
  var pinInput = document.getElementById("pinConfirmInput");
  var actionEl = document.getElementById("pinConfirmAction");
  if (!modalEl || !modalForm || !pinInput || typeof bootstrap === "undefined") return;

  var bsModal = new bootstrap.Modal(modalEl);
  var pendingForm = null;

  document.querySelectorAll("form.js-pin-form").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      var hiddenPin = form.querySelector('input[name="pin"]');
      if (hiddenPin && hiddenPin.value.length === 4) {
        return; // Already populated from modal
      }
      event.preventDefault();
      pendingForm = form;
      pinInput.value = "";
      if (actionEl) {
        actionEl.textContent = form.getAttribute("data-pin-action") || "Confirm this action with your PIN.";
      }
      bsModal.show();
    });
  });

  modalEl.addEventListener("shown.bs.modal", function () {
    pinInput.focus();
  });

  modalForm.addEventListener("submit", function (event) {
    event.preventDefault();
    if (!pendingForm) return;
    var hiddenPin = pendingForm.querySelector('input[name="pin"]');
    if (!hiddenPin) {
      hiddenPin = document.createElement("input");
      hiddenPin.type = "hidden";
      hiddenPin.name = "pin";
      pendingForm.appendChild(hiddenPin);
    }
    hiddenPin.value = pinInput.value.trim();
    bsModal.hide();
    HTMLFormElement.prototype.submit.call(pendingForm);
  });

  // Auto-dismiss flash toasts after 4 seconds
  document.querySelectorAll(".flash-stack .app-alert").forEach(function (alertEl) {
    setTimeout(function () {
      try {
        bootstrap.Alert.getOrCreateInstance(alertEl).close();
      } catch (e) {}
    }, 4000);
  });
});
