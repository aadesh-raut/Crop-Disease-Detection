/* Central Fetch API Wrapper */
(function () {
  class ApiError extends Error {
    constructor(message, status, payload = null) {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.payload = payload;
    }
  }

  function buildUrl(path) {
    const base = window.APP_CONFIG.API_BASE_URL.replace(/\/+$/, "");
    if (path.startsWith("http://") || path.startsWith("https://")) return path;
    return `${base}${path.startsWith("/") ? "" : "/"}${path}`;
  }

  function parseFastApiError(payload, status) {
    if (!payload) return `Request failed (HTTP ${status}).`;
    if (typeof payload.detail === "string") return payload.detail;
    if (payload.detail && typeof payload.detail === "object" && !Array.isArray(payload.detail)) {
      if (typeof payload.detail.message === "string") return payload.detail.message;
    }
    if (Array.isArray(payload.detail)) {
      return payload.detail
        .map((err) => {
          const field = Array.isArray(err.loc) ? err.loc.filter((p) => p !== "body").join(".") : "";
          return field ? `${field}: ${err.msg}` : err.msg;
        })
        .join(" | ");
    }
    if (typeof payload.message === "string") return payload.message;
    return `Request failed (HTTP ${status}).`;
  }

  function loginPagePath() {
    return window.location.pathname.includes("/pages/") ? "../login.html" : "login.html";
  }

  async function request(path, options = {}) {
    const {
      method = "GET",
      body = null,
      isFormData = false,
      auth = true,
      expectBlob = false,
      redirectOn401 = true,
    } = options;

    const headers = {};
    if (auth) {
      const token = sessionStorage.getItem("agrifield_access_token");
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }
    }
    if (body !== null && !isFormData) {
      headers["Content-Type"] = "application/json";
    }

    let response;
    try {
      response = await fetch(buildUrl(path), {
        method,
        headers,
        body: body === null ? undefined : isFormData ? body : JSON.stringify(body),
      });
    } catch (_networkErr) {
      throw new ApiError(
        `Unable to reach the backend server at ${window.APP_CONFIG.API_BASE_URL}. Please ensure FastAPI is running.`,
        0
      );
    }

    if (response.status === 401) {
      let payload = null;
      try {
        payload = await response.json();
      } catch (_e) {
        payload = null;
      }
      const message = parseFastApiError(payload, 401);
      if (auth && redirectOn401) {
        sessionStorage.removeItem("agrifield_access_token");
        sessionStorage.removeItem("agrifield_user");
        const loginUrl = `${loginPagePath()}?reason=expired`;
        window.location.href = loginUrl;
      }
      throw new ApiError(message, 401, payload);
    }

    if (!response.ok) {
      let payload = null;
      try {
        payload = await response.json();
      } catch (_e) {
        payload = null;
      }
      throw new ApiError(parseFastApiError(payload, response.status), response.status, payload);
    }

    if (expectBlob) {
      const blob = await response.blob();
      return {
        blob,
        blobUrl: URL.createObjectURL(blob),
        contentType: response.headers.get("Content-Type") || blob.type || "application/octet-stream",
      };
    }

    if (response.status === 204) return null;
    const text = await response.text();
    if (!text) return null;
    try {
      return JSON.parse(text);
    } catch (_e) {
      return text;
    }
  }

  window.API = {
    ApiError,
    get: (path, opts = {}) => request(path, { ...opts, method: "GET" }),
    post: (path, body, opts = {}) => request(path, { ...opts, method: "POST", body }),
    put: (path, body, opts = {}) => request(path, { ...opts, method: "PUT", body }),
    patch: (path, body, opts = {}) => request(path, { ...opts, method: "PATCH", body }),
    upload: (path, formData, opts = {}) =>
      request(path, { ...opts, method: "POST", body: formData, isFormData: true }),
    getBlob: (path, opts = {}) => request(path, { ...opts, method: "GET", expectBlob: true }),
  };
})();
