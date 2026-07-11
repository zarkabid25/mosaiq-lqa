import { store } from "@/store";
import { logout } from "@/store/features/auth/authSlice";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL + "/api";

export type UploadProgress = {
  loaded: number;
  total: number | null;
  percent: number | null;
};

export type BlobResponse = {
  blob: Blob;
  headers: Headers;
};

function handleAuthError() {
  if (typeof window === "undefined") return;

  const currentPath = window.location.pathname;
  if (currentPath === "/login") return;

  const state = store.getState();
  const hasToken = state.auth.token || localStorage.getItem("token");

  if (hasToken) {
    store.dispatch(logout());
  }

  window.location.href = "/login";
}

function buildRequestHeaders(
  customToken?: string | null,
  isFormData = false,
): Record<string, string> {
  const headers: Record<string, string> = {
    ...(customToken && { Authorization: `Bearer ${customToken}` }),
    "ngrok-skip-browser-warning": "true",
  };

  if (!isFormData) {
    headers["Content-Type"] = "application/json";
  }

  return headers;
}

function resolveApiUrl(url: string) {
  const isAbsolute = /^https?:\/\//i.test(url);
  return isAbsolute ? url : `${API_BASE_URL}${url}`;
}

function getErrorMessage(error: any) {
  if (error?.detail) {
    return error.detail;
  }

  if (error?.message) {
    return error.message;
  }

  if (
    error?.non_field_errors &&
    Array.isArray(error.non_field_errors)
  ) {
    return error.non_field_errors[0];
  }

  if (typeof error === "string") {
    return error;
  }

  return "API Error";
}

export async function apiRequest<T>(
  url: string,
  method: "GET" | "POST" | "PUT" | "DELETE" | "PATCH",
  data?: any,
  token?: string
): Promise<T> {
  const customToken = token || store.getState().auth.token; // 🔥 Get token directly from Redux store

  try {
    const isFormData =
      typeof window !== "undefined" && data instanceof FormData;
    const headers = buildRequestHeaders(customToken, isFormData);
    const finalUrl = resolveApiUrl(url);
    const res = await fetch(finalUrl, {
      method,
      credentials: "include", // Include cookies in the request
      headers,
      body: data ? (isFormData ? data : JSON.stringify(data)) : undefined,
    });

    if (!res.ok) {
      const error = await res.json().catch(() => ({}));

      if (res.status === 401) {
        handleAuthError();
      }

      throw {
        message: getErrorMessage(error),
        status: res.status,
        payload: error,
        type: "API_ERROR",
      };
    }

    return res.json();
  } catch (error: any) {
    if (error.type === "API_ERROR") {
      if (error.status === 401) {
        handleAuthError();
      }
      throw error;
    }

    if (error instanceof TypeError && error.message.includes("fetch")) {
      throw {
        message:
          "Unable to connect to server. Please check your internet connection.",
        status: 0,
        payload: null,
        type: "NETWORK_ERROR",
      };
    }

    throw {
      message: error.message || "Network error occurred. Please try again.",
      status: 0,
      payload: error,
      type: "NETWORK_ERROR",
    };
  }
}

// Blob download helper that includes the same auth/headers behavior
export async function apiRequestBlob(
  url: string,
  method: "GET" | "POST" | "PUT" | "DELETE" | "PATCH",
  data?: any,
  token?: string
): Promise<BlobResponse> {
  const customToken = token || store.getState().auth.token;

  const isFormData = typeof window !== "undefined" && data instanceof FormData;
  const headers = buildRequestHeaders(customToken, isFormData);
  const finalUrl = resolveApiUrl(url);
  const res = await fetch(finalUrl, {
    method,
    credentials: "include",
    headers,
    body: data ? (isFormData ? data : JSON.stringify(data)) : undefined,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");

    if (res.status === 401) {
      handleAuthError();
    }

    throw new Error(text || "API Error");
  }
  return {
    blob: await res.blob(),
    headers: res.headers,
  };
}

export async function apiRequestUpload<T>(
  url: string,
  method: "POST" | "PUT" | "PATCH",
  data: FormData,
  options?: {
    onUploadProgress?: (progress: UploadProgress) => void;
    token?: string;
  },
): Promise<T> {
  const customToken = options?.token || store.getState().auth.token;
  const headers = buildRequestHeaders(customToken, true);
  const finalUrl = resolveApiUrl(url);

  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();

    xhr.open(method, finalUrl, true);
    xhr.withCredentials = true;

    Object.entries(headers).forEach(([key, value]) => {
      xhr.setRequestHeader(key, value);
    });

    xhr.upload.addEventListener("progress", (event) => {
      const total = event.lengthComputable ? event.total : null;
      const percent =
        total && total > 0
          ? Math.round((event.loaded * 100) / total)
          : null;

      options?.onUploadProgress?.({
        loaded: event.loaded,
        total,
        percent,
      });
    });

    xhr.onload = () => {
      const responseText = xhr.responseText;
      let payload: any = {};

      if (responseText) {
        try {
          payload = JSON.parse(responseText);
        } catch {
          payload = responseText;
        }
      }

      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(payload as T);
        return;
      }

      if (xhr.status === 401) {
        handleAuthError();
      }

      reject({
        message: getErrorMessage(payload),
        status: xhr.status,
        payload,
        type: "API_ERROR",
      });
    };

    xhr.onerror = () => {
      reject({
        message:
          "Unable to connect to server. Please check your internet connection.",
        status: 0,
        payload: null,
        type: "NETWORK_ERROR",
      });
    };

    xhr.onabort = () => {
      reject({
        message: "Upload was cancelled.",
        status: 0,
        payload: null,
        type: "NETWORK_ERROR",
      });
    };

    xhr.send(data);
  });
}
