/* Central API & App Configuration */
window.APP_CONFIG = {
  // Configurable via window.API_BASE_URL_OVERRIDE before scripts load if needed.
  API_BASE_URL: window.API_BASE_URL_OVERRIDE || "http://127.0.0.1:8001",
  MAX_UPLOAD_SIZE_MB: 5,
  ALLOWED_IMAGE_EXTENSIONS: [".jpg", ".jpeg", ".png", ".webp"],
  ALLOWED_DOC_EXTENSIONS: [".pdf", ".jpg", ".jpeg", ".png", ".webp"],
  ALLOWED_IMAGE_TYPES: ["image/jpeg", "image/png", "image/webp"],
  ALLOWED_DOC_TYPES: ["application/pdf", "image/jpeg", "image/png", "image/webp"],
};
