/**
 * LibraSpace Global Frontend Interactions
 * - Light/Dark theme persistence
 * - Responsive mobile menu & dashboard sidebar toggle
 * - Show/Hide password fields
 * - Flash dismissal & confirmation dialogs
 * - Loading indicator on form submission
 */

(function () {
  const root = document.documentElement;
  const THEME_KEY = "libraspace_theme";

  function applyTheme(theme) {
    root.setAttribute("data-theme", theme);
    localStorage.setItem(THEME_KEY, theme);
    document.querySelectorAll("[data-theme-icon]").forEach((icon) => {
      icon.className = theme === "dark" ? "fa-solid fa-sun" : "fa-solid fa-moon";
    });
  }

  const savedTheme = localStorage.getItem(THEME_KEY) || "light";
  applyTheme(savedTheme);

  document.addEventListener("DOMContentLoaded", () => {
    const sortSelect = document.getElementById("sortSelect");
    if (sortSelect) {
      sortSelect.addEventListener("change", () => sortSelect.form.submit());
    }

    // Re-sync icons once DOM is ready
    applyTheme(localStorage.getItem(THEME_KEY) || "light");

    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
        applyTheme(next);
      });
    });

    // Public mobile navbar toggle
    const mobileBtn = document.getElementById("mobileMenuBtn");
    const navLinks = document.getElementById("publicNavLinks");
    if (mobileBtn && navLinks) {
      mobileBtn.addEventListener("click", () => {
        navLinks.classList.toggle("open");
      });
    }

    // Dashboard sidebar toggle
    const sidebarBtn = document.getElementById("sidebarToggleBtn");
    const sidebar = document.getElementById("dashboardSidebar");
    if (sidebarBtn && sidebar) {
      sidebarBtn.addEventListener("click", () => {
        sidebar.classList.toggle("open");
      });
    }

    // Show / Hide Password buttons
    document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetId = btn.getAttribute("data-toggle-password");
        const input = document.getElementById(targetId);
        if (!input) return;
        const showing = input.type === "text";
        input.type = showing ? "password" : "text";
        const icon = btn.querySelector("i");
        if (icon) {
          icon.className = showing ? "fa-regular fa-eye" : "fa-regular fa-eye-slash";
        }
      });
    });

    // Dismissible flash alerts
    document.querySelectorAll("[data-dismiss-alert]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const alert = btn.closest(".alert");
        if (alert) alert.remove();
      });
    });

    // Auto-dismiss non-error alerts after 5s
    setTimeout(() => {
      document.querySelectorAll(".flash-stack .alert-success, .flash-stack .alert-info").forEach((el) => {
        el.remove();
      });
    }, 5500);

    // Confirmation modal for dangerous/protected actions
    const modal = document.getElementById("confirmModal");
    const modalTitle = document.getElementById("confirmModalTitle");
    const modalMessage = document.getElementById("confirmModalMessage");
    const modalConfirmBtn = document.getElementById("confirmModalProceed");
    const modalCancelBtn = document.getElementById("confirmModalCancel");
    let pendingForm = null;

    if (modal && modalConfirmBtn && modalCancelBtn) {
      document.querySelectorAll("[data-confirm]").forEach((trigger) => {
        trigger.addEventListener("click", (e) => {
          const form = trigger.closest("form");
          if (!form) return;
          e.preventDefault();
          pendingForm = form;
          modalTitle.textContent = trigger.getAttribute("data-confirm-title") || "Confirm Action";
          modalMessage.textContent = trigger.getAttribute("data-confirm") || "Are you sure you want to continue?";
          modal.classList.add("open");
        });
      });

      modalCancelBtn.addEventListener("click", () => {
        pendingForm = null;
        modal.classList.remove("open");
      });

      modalConfirmBtn.addEventListener("click", () => {
        modal.classList.remove("open");
        if (pendingForm) pendingForm.submit();
      });
    }

    // Loading state on form submit
    document.querySelectorAll("form[data-loading]").forEach((form) => {
      form.addEventListener("submit", () => {
        const submitBtn = form.querySelector("button[type='submit']");
        if (submitBtn && !submitBtn.disabled) {
          submitBtn.disabled = true;
          const label = submitBtn.getAttribute("data-loading-text") || "Please wait...";
          submitBtn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> ${label}`;
        }
      });
    });
  });
})();

// Live book search suggestions on public/dashboard search bars
(function () {
  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("form[action$='/books'] input[name='q']").forEach((input) => {
      const form = input.closest("form");
      if (!form) return;
      form.classList.add("search-suggest-wrap");

      const box = document.createElement("div");
      box.className = "search-suggest-box";
      box.setAttribute("role", "listbox");
      form.appendChild(box);

      let timer = null;
      input.setAttribute("autocomplete", "off");

      input.addEventListener("input", () => {
        clearTimeout(timer);
        const val = (input.value || "").trim();
        if (val.length < 2) {
          box.classList.remove("open");
          box.innerHTML = "";
          return;
        }
        timer = setTimeout(async () => {
          try {
            const res = await fetch(`/api/search-suggestions?q=${encodeURIComponent(val)}`);
            const data = await res.json();
            if (!data.suggestions || !data.suggestions.length) {
              box.classList.remove("open");
              box.innerHTML = "";
              return;
            }
            box.innerHTML = data.suggestions
              .map(
                (item) => `
                  <a class="search-suggest-item" href="/books/${item.id}" role="option">
                    <div>
                      <strong>${item.title}</strong>
                      <div style="font-size:0.78rem; color:var(--text-secondary);">${item.author}</div>
                    </div>
                    <span class="badge ${item.available_quantity > 0 ? "badge-success" : "badge-warning"}">
                      ${item.available_quantity > 0 ? `${item.available_quantity} avail` : "Out"}
                    </span>
                  </a>
                `
              )
              .join("");
            box.classList.add("open");
          } catch (_err) {
            box.classList.remove("open");
          }
        }, 220);
      });

      document.addEventListener("click", (e) => {
        if (!form.contains(e.target)) {
          box.classList.remove("open");
        }
      });
    });
  });
})();
