const BASE_URL = "http://127.0.0.1:8000";

export function getToken() {
  return localStorage.getItem("finsync_token");
}

export function setToken(token) {
  localStorage.setItem("finsync_token", token);
}

export function clearToken() {
  localStorage.removeItem("finsync_token");
}

async function request(path, options = {}) {
  const token = getToken();
  const headers = {
    ...(options.isFormData ? {} : { "Content-Type": "application/json" }),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };

  const response = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers,
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || `Request failed (${response.status})`);
  }
  return data;
}

export const authApi = {
  register: (payload) =>
    request("/api/auth/register", { method: "POST", body: JSON.stringify(payload) }),
  login: async (payload) => {
    const data = await request("/api/auth/login", { method: "POST", body: JSON.stringify(payload) });
    if (data.jwt_token) setToken(data.jwt_token);
    return data;
  },
  logout: async () => {
    try {
      await request("/api/auth/logout", { method: "POST" });
    } finally {
      clearToken();
    }
  },
  me: () => request("/api/auth/me"),
};

export const finsyncApi = {
  getDashboard: async () => {
    try {
      const data = await request("/api/dashboard");
      localStorage.setItem("finsync_cache_dashboard", JSON.stringify(data));
      return { data, fromCache: false };
    } catch (err) {
      const cached = localStorage.getItem("finsync_cache_dashboard");
      if (cached) return { data: JSON.parse(cached), fromCache: true };
      throw err;
    }
  },
  getAccounts: () => request("/api/accounts"),
  createAccount: (payload) =>
    request("/api/accounts", { method: "POST", body: JSON.stringify(payload) }),
  deleteAccount: (accountId) =>
    request(`/api/accounts/${accountId}`, { method: "DELETE" }),

  getCategories: () => request("/api/categories"),
  createCategory: (payload) =>
    request("/api/categories", { method: "POST", body: JSON.stringify(payload) }),

  getTransactions: async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.account_id) params.set("account_id", filters.account_id);
    if (filters.category_id) params.set("category_id", filters.category_id);
    if (filters.review_status) params.set("review_status", filters.review_status);
    const qs = params.toString() ? `?${params.toString()}` : "";
    try {
      const data = await request(`/api/transactions${qs}`);
      localStorage.setItem("finsync_cache_transactions", JSON.stringify(data));
      return { data, fromCache: false };
    } catch (err) {
      const cached = localStorage.getItem("finsync_cache_transactions");
      if (cached) return { data: JSON.parse(cached), fromCache: true };
      throw err;
    }
  },
  addManualTransaction: (payload) =>
    request("/api/transactions/manual", { method: "POST", body: JSON.stringify(payload) }),
  processSmsTransaction: (payload) =>
    request("/api/transactions/sms", { method: "POST", body: JSON.stringify(payload) }),
  uploadOcrReceipt: (file) => {
    const formData = new FormData();
    formData.append("file", file);
    return request("/api/transactions/ocr", { method: "POST", body: formData, isFormData: true });
  },
  patchTransaction: (transactionId, payload) =>
    request(`/api/transactions/${transactionId}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteTransaction: (transactionId) =>
    request(`/api/transactions/${transactionId}`, { method: "DELETE" }),

  getBudgets: () => request("/api/budgets"),
  createBudget: (payload) =>
    request("/api/budgets", { method: "POST", body: JSON.stringify(payload) }),
  deleteBudget: (budgetId) =>
    request(`/api/budgets/${budgetId}`, { method: "DELETE" }),

  getRecurringExpenses: () => request("/api/recurring-expenses"),
  createRecurringExpense: (payload) =>
    request("/api/recurring-expenses", { method: "POST", body: JSON.stringify(payload) }),
  processDueRecurring: () =>
    request("/api/recurring-expenses/process-due", { method: "POST" }),

  getBillSplits: () => request("/api/bill-splits"),
  createBillSplit: (payload) =>
    request("/api/transactions/split", { method: "POST", body: JSON.stringify(payload) }),
  settleParticipant: (splitId, participantId) =>
    request(`/api/bill-splits/${splitId}/participants/${participantId}/settle`, { method: "PATCH" }),

  getNotifications: () => request("/api/notifications"),
  markNotificationRead: (notificationId) =>
    request(`/api/notifications/${notificationId}/read`, { method: "PATCH" }),
};