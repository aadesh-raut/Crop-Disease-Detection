/* Session Authentication & Role-Based Navigation Helper */
(function () {
  const TOKEN_KEY = "agrifield_access_token";
  const USER_KEY = "agrifield_user";

  function isInPagesDir() {
    return window.location.pathname.includes("/pages/");
  }

  function resolvePath(targetFromRoot) {
    return isInPagesDir() ? `../${targetFromRoot}` : targetFromRoot;
  }

  function getToken() {
    return sessionStorage.getItem(TOKEN_KEY);
  }

  function getStoredUser() {
    try {
      const raw = sessionStorage.getItem(USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (_e) {
      return null;
    }
  }

  function saveSession(token, user) {
    sessionStorage.setItem(TOKEN_KEY, token);
    sessionStorage.setItem(USER_KEY, JSON.stringify(user));
  }

  function clearSession() {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(USER_KEY);
  }

  function dashboardForUser(user) {
    if (!user) return resolvePath("login.html");
    if (user.role === "FARMER") return resolvePath("pages/farmer-dashboard.html");
    if (user.role === "ADMIN") return resolvePath("pages/admin-dashboard.html");
    if (user.role === "SPECIALIST") {
      return user.verification_status === "APPROVED"
        ? resolvePath("pages/specialist-dashboard.html")
        : resolvePath("pages/specialist-verification.html");
    }
    return resolvePath("login.html");
  }

  async function refreshCurrentUser() {
    const user = await window.API.get("/api/auth/me");
    sessionStorage.setItem(USER_KEY, JSON.stringify(user));
    return user;
  }

  async function logout() {
    try {
      if (getToken()) {
        await window.API.post("/api/auth/logout", {}, { redirectOn401: false });
      }
    } catch (_e) {
      // Always clear client session even if token already expired or network fails
    } finally {
      clearSession();
      window.location.href = resolvePath("login.html");
    }
  }

  async function requireAuth(allowedRoles = [], options = {}) {
    const { requireApprovedSpecialist = false } = options;
    const token = getToken();
    if (!token) {
      window.location.href = `${resolvePath("login.html")}?reason=required`;
      return null;
    }

    let user;
    try {
      // Always verify against the authoritative backend /api/auth/me endpoint
      user = await refreshCurrentUser();
    } catch (_err) {
      return null;
    }

    if (allowedRoles.length && !allowedRoles.includes(user.role)) {
      window.location.href = dashboardForUser(user);
      return null;
    }

    if (
      requireApprovedSpecialist &&
      user.role === "SPECIALIST" &&
      user.verification_status !== "APPROVED"
    ) {
      window.location.href = resolvePath("pages/specialist-verification.html");
      return null;
    }

    hydrateShell(user);
    return user;
  }

  function injectLanguageSwitcher(user) {
    const activeLang = (user && user.preferred_language) || (window.I18N ? window.I18N.getLang() : "en");
    if (window.I18N) {
      window.I18N.applyLang(activeLang);
    }

    const topbarRight = document.querySelector(".topbar-right");
    if (!topbarRight) return;

    let langSelect = document.getElementById("global-lang-select");
    if (!langSelect) {
      langSelect = document.createElement("select");
      langSelect.id = "global-lang-select";
      langSelect.setAttribute("aria-label", "Language");
      langSelect.setAttribute("data-no-i18n", "true");
      langSelect.style.cssText =
        "width:auto;min-width:130px;padding:0.35rem 0.55rem;border:1px solid var(--border);border-radius:var(--radius-sm);background:#fff;font-size:0.85rem;color:var(--text-main);";
      langSelect.innerHTML = [
        '<option value="en">English</option>',
        '<option value="mr">मराठी (Marathi)</option>',
        '<option value="hi">हिन्दी (Hindi)</option>',
      ].join("");

      const anchor = topbarRight.querySelector(".user-chip") || document.getElementById("logout-btn");
      if (anchor) {
        topbarRight.insertBefore(langSelect, anchor);
      } else {
        topbarRight.prepend(langSelect);
      }
    }

    langSelect.value = activeLang;

    if (!langSelect.dataset.bound) {
      langSelect.dataset.bound = "true";
      langSelect.addEventListener("change", async () => {
        const nextLang = langSelect.value;
        const previousLang = window.I18N ? window.I18N.getLang() : "en";
        if (window.I18N) {
          window.I18N.applyLang(nextLang);
        }
        try {
          const updatedUser = await window.API.patch("/api/auth/me/language", {
            preferred_language: nextLang,
          });
          sessionStorage.setItem(USER_KEY, JSON.stringify(updatedUser));
          if (window.I18N && updatedUser.preferred_language) {
            window.I18N.applyLang(updatedUser.preferred_language);
          }
        } catch (err) {
          if (window.I18N) {
            window.I18N.applyLang(previousLang);
          }
          langSelect.value = previousLang;
          const alertEl = document.querySelector('[id$="-alert"]');
          if (alertEl && window.Utils && window.Utils.showAlert) {
            window.Utils.showAlert(
              alertEl.id,
              err.message || "Could not save your language preference."
            );
          }
        }
      });
    }
  }

  function hydrateShell(user) {
    const nameEl = document.getElementById("topbar-user-name");
    const roleEl = document.getElementById("topbar-user-role");
    if (nameEl) nameEl.textContent = user.full_name;
    if (roleEl) {
      roleEl.textContent =
        user.role === "SPECIALIST" && user.verification_status
          ? `${user.role} · ${window.Utils.humanStatus(user.verification_status)}`
          : user.role;
    }

    injectLanguageSwitcher(user);

    const logoutBtn = document.getElementById("logout-btn");
    if (logoutBtn && !logoutBtn.dataset.bound) {
      logoutBtn.dataset.bound = "true";
      logoutBtn.addEventListener("click", (e) => {
        e.preventDefault();
        logout();
      });
    }

    const menuBtn = document.getElementById("mobile-menu-btn");
    const sidebar = document.getElementById("sidebar");
    const overlay = document.getElementById("sidebar-overlay");
    if (menuBtn && sidebar && overlay && !menuBtn.dataset.bound) {
      menuBtn.dataset.bound = "true";
      const toggle = () => {
        sidebar.classList.toggle("open");
        overlay.classList.toggle("open");
      };
      menuBtn.addEventListener("click", toggle);
      overlay.addEventListener("click", toggle);
    }

    // Hide specialist consultation nav links until APPROVED
    if (user.role === "SPECIALIST" && user.verification_status !== "APPROVED") {
      document.querySelectorAll("[data-requires-approved]").forEach((el) => {
        el.classList.add("hidden");
      });
    }
  }

  window.Auth = {
    getToken,
    getStoredUser,
    saveSession,
    clearSession,
    dashboardForUser,
    refreshCurrentUser,
    logout,
    requireAuth,
    hydrateShell,
  };
})();
