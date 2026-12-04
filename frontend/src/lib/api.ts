/**
 * API client for Project Command Center backend.
 * Handles authentication, token refresh, and error normalization.
 */

import axios, { AxiosError, AxiosInstance, AxiosRequestConfig } from "axios";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

let accessToken: string | null = null;
let refreshToken: string | null = null;

export function setTokens(access: string, refresh: string) {
  accessToken = access;
  refreshToken = refresh;
  if (typeof window !== "undefined") {
    localStorage.setItem("pcc_access_token", access);
    localStorage.setItem("pcc_refresh_token", refresh);
  }
}

export function clearTokens() {
  accessToken = null;
  refreshToken = null;
  if (typeof window !== "undefined") {
    localStorage.removeItem("pcc_access_token");
    localStorage.removeItem("pcc_refresh_token");
  }
}

export function loadTokensFromStorage() {
  if (typeof window !== "undefined") {
    accessToken = localStorage.getItem("pcc_access_token");
    refreshToken = localStorage.getItem("pcc_refresh_token");
  }
}

const apiClient: AxiosInstance = axios.create({
  baseURL: `${BASE_URL}/api`,
  timeout: 30000,
  headers: {
    "Content-Type": "application/json",
  },
});

// Request interceptor — attach token
apiClient.interceptors.request.use((config) => {
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`;
  }
  return config;
});

// Response interceptor — handle 401 with token refresh
let isRefreshing = false;
let refreshSubscribers: ((token: string) => void)[] = [];

function subscribeTokenRefresh(cb: (token: string) => void) {
  refreshSubscribers.push(cb);
}

function onRefreshed(token: string) {
  refreshSubscribers.forEach((cb) => cb(token));
  refreshSubscribers = [];
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as AxiosRequestConfig & {
      _retry?: boolean;
    };

    if (error.response?.status === 401 && !originalRequest._retry) {
      if (isRefreshing) {
        return new Promise((resolve) => {
          subscribeTokenRefresh((token) => {
            originalRequest.headers = {
              ...originalRequest.headers,
              Authorization: `Bearer ${token}`,
            };
            resolve(apiClient(originalRequest));
          });
        });
      }

      originalRequest._retry = true;
      isRefreshing = true;

      try {
        const stored =
          typeof window !== "undefined"
            ? localStorage.getItem("pcc_refresh_token")
            : null;
        const currentRefresh = refreshToken || stored;

        if (!currentRefresh) {
          clearTokens();
          window.location.href = "/login";
          return Promise.reject(error);
        }

        const response = await axios.post(`${BASE_URL}/api/auth/refresh/`, {
          refresh: currentRefresh,
        });

        const newAccess = response.data.access;
        setTokens(newAccess, currentRefresh);
        onRefreshed(newAccess);
        isRefreshing = false;

        originalRequest.headers = {
          ...originalRequest.headers,
          Authorization: `Bearer ${newAccess}`,
        };
        return apiClient(originalRequest);
      } catch (refreshError) {
        isRefreshing = false;
        clearTokens();
        if (typeof window !== "undefined") {
          window.location.href = "/login";
        }
        return Promise.reject(refreshError);
      }
    }

    return Promise.reject(error);
  }
);

// ============================================================
// API methods
// ============================================================

export const api = {
  // Auth
  auth: {
    login: (username: string, password: string) =>
      apiClient.post("/auth/login/", { username, password }),
    logout: (refresh: string) =>
      apiClient.post("/auth/logout/", { refresh }),
    me: () => apiClient.get("/auth/me/"),
    register: (data: { username: string; password: string; email?: string }) =>
      apiClient.post("/auth/register/", data),
  },

  // Projects
  projects: {
    list: (params?: Record<string, unknown>) =>
      apiClient.get("/projects/", { params }),
    detail: (id: string) => apiClient.get(`/projects/${id}/`),
    update: (id: string, data: Record<string, unknown>) =>
      apiClient.patch(`/projects/${id}/`, data),
    sync: (id: string) => apiClient.post(`/projects/${id}/sync/`),
    archive: (id: string) => apiClient.post(`/projects/${id}/archive/`),
    restore: (id: string) => apiClient.post(`/projects/${id}/restore/`),
    stats: () => apiClient.get("/projects/stats/"),
    attention: () => apiClient.get("/projects/attention/"),
    tags: () => apiClient.get("/projects/tags/"),
  },

  // GitHub
  github: {
    status: () => apiClient.get("/github/status/"),
    oauthInit: () => apiClient.get("/github/oauth/init/"),
    connectPAT: (token: string) => apiClient.post("/github/connect-pat/", { token }),
    disconnect: () => apiClient.delete("/github/status/"),
    repositories: (params?: Record<string, unknown>) =>
      apiClient.get("/github/repositories/", { params }),
    mappings: (params?: Record<string, unknown>) =>
      apiClient.get("/github/mappings/", { params }),
    confirmMapping: (id: string) =>
      apiClient.post(`/github/mappings/${id}/confirm/`),
    rejectMapping: (id: string) =>
      apiClient.post(`/github/mappings/${id}/reject/`),
  },

  // Deployments
  deployments: {
    list: (params?: Record<string, unknown>) =>
      apiClient.get("/deployments/", { params }),
    // Multi-account management
    accounts: {
      list: (params?: Record<string, unknown>) =>
        apiClient.get("/deployments/accounts/", { params }),
      detail: (id: string) => apiClient.get(`/deployments/accounts/${id}/`),
      create: (data: { provider: string; api_token: string; account_label?: string }) =>
        apiClient.post("/deployments/accounts/", data),
      update: (id: string, data: { account_label: string }) =>
        apiClient.patch(`/deployments/accounts/${id}/relabel/`, data),
      remove: (id: string) => apiClient.delete(`/deployments/accounts/${id}/`),
      verify: (id: string) => apiClient.post(`/deployments/accounts/${id}/verify/`),
      sync: (id: string) => apiClient.post(`/deployments/accounts/${id}/sync/`),
      summary: () => apiClient.get("/deployments/accounts/summary/"),
    },
    // Legacy (backward compat)
    credentials: () => apiClient.get("/deployments/credentials/"),
    addCredential: (provider: string, api_token: string) =>
      apiClient.post("/deployments/credentials/", { provider, api_token }),
    removeCredential: (id: string) =>
      apiClient.delete(`/deployments/credentials/${id}/`),
    verifyCredential: (id: string) =>
      apiClient.post(`/deployments/credentials/${id}/verify/`),
    syncCredential: (id: string) =>
      apiClient.post(`/deployments/credentials/${id}/sync/`),
  },

  // Scanner
  scanner: {
    config: () => apiClient.get("/scanner/config/"),
    updateConfig: (data: Record<string, unknown>) =>
      apiClient.put("/scanner/config/", data),
    trigger: () => apiClient.post("/scanner/scan/"),
    triggerLocation: (location: string) =>
      apiClient.post("/scanner/scan/", { location }),
    defaults: () => apiClient.get("/scanner/defaults/"),
  },

  // Sync
  sync: {
    status: () => apiClient.get("/sync/status/"),
    all: () => apiClient.post("/sync/all/"),
    github: () => apiClient.post("/sync/github/"),
    deployments: () => apiClient.post("/sync/deployments/"),
    history: () => apiClient.get("/sync/history/"),
    events: (limit?: number) =>
      apiClient.get("/sync/events/", { params: { limit } }),
  },

  // AI Deployment Agent
  agent: {
    getOverview: () => apiClient.get("/agent/overview/"),
    getTasks: (params?: { status?: string; task_type?: string; search?: string }) =>
      apiClient.get("/agent/tasks/", { params }),
    getTask: (id: string) => apiClient.get(`/agent/tasks/${id}/`),
    getTaskByProject: (projectId: string) =>
      apiClient.get("/agent/by-project/", { params: { project_id: projectId } }),
    analyze: (data: { project_id?: string; all?: boolean }) =>
      apiClient.post("/agent/analyze/", data),
    oneClick: (data: { project_id: string; mode: "full_pipeline" | "github_push" | "deploy_only" }) =>
      apiClient.post("/agent/one-click/", data),
    approve: (id: string) => apiClient.post(`/agent/tasks/${id}/approve/`),
    reject: (id: string, reason?: string) =>
      apiClient.post(`/agent/tasks/${id}/reject/`, { reason }),
    retry: (id: string) => apiClient.post(`/agent/tasks/${id}/retry/`),
    cancel: (id: string) => apiClient.post(`/agent/tasks/${id}/cancel/`),
    restore: (id: string) => apiClient.post(`/agent/tasks/${id}/restore/`),
    setEnvVars: (id: string, env_vars: Record<string, string>) =>
      apiClient.post(`/agent/tasks/${id}/set-env-vars/`, { env_vars }),
  },
};

export default apiClient;
