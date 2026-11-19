import type {
  GoogleAuthRequest,
  GoogleLoginUrlData,
  LoginRequest,
  LogoutRequest,
  LogoutResponse,
  PasswordResetConfirmRequest,
  PasswordResetConfirmResponse,
  PasswordResetRequest,
  PasswordResetRequestResponse,
  RefreshRequest,
  RefreshTokenData,
  RegisterRequest,
  TokenResponseData,
  UserData,
} from '../types';
import { requestData, requestEnvelope } from './httpClient';
import { tokenStorage } from './tokenStorage';

export async function register(payload: RegisterRequest): Promise<UserData> {
  return requestData<UserData>('/api/v1/auth/register', {
    method: 'POST',
    body: payload,
    requiresAuth: false,
    skipAuthRefresh: true,
  });
}

export async function login(payload: LoginRequest): Promise<TokenResponseData> {
  const data = await requestData<TokenResponseData>('/api/v1/auth/login', {
    method: 'POST',
    body: payload,
    requiresAuth: false,
    skipAuthRefresh: true,
  });
  tokenStorage.setTokens({
    access_token: data.access_token,
    refresh_token: data.refresh_token,
  });
  return data;
}

export async function refreshToken(payload: RefreshRequest): Promise<RefreshTokenData> {
  const data = await requestData<RefreshTokenData>('/api/v1/auth/refresh', {
    method: 'POST',
    body: payload,
    requiresAuth: false,
    skipAuthRefresh: true,
  });
  tokenStorage.setTokens({
    access_token: data.access_token,
    refresh_token: data.refresh_token ?? payload.refresh_token,
  });
  return data;
}

export async function logout(payload: LogoutRequest): Promise<LogoutResponse> {
  try {
    return await requestEnvelope<LogoutResponse>('/api/v1/auth/logout', {
      method: 'POST',
      body: payload,
      requiresAuth: false,
      skipAuthRefresh: true,
    });
  } finally {
    tokenStorage.clearTokens();
  }
}

export async function getMe(): Promise<UserData> {
  return requestData<UserData>('/api/v1/auth/me', {
    method: 'GET',
  });
}

export async function getGoogleAuthUrl(params?: { state?: string | null }): Promise<GoogleLoginUrlData> {
  return requestData<GoogleLoginUrlData>('/api/v1/auth/google/url', {
    method: 'GET',
    query: { state: params?.state },
    requiresAuth: false,
    skipAuthRefresh: true,
  });
}

export async function googleCallbackRedirect(params?: {
  code?: string | null;
  state?: string | null;
  error?: string | null;
  error_description?: string | null;
}): Promise<unknown> {
  return requestEnvelope<unknown>('/api/v1/auth/google/callback', {
    method: 'GET',
    query: {
      code: params?.code,
      state: params?.state,
      error: params?.error,
      error_description: params?.error_description,
    },
    requiresAuth: false,
    skipAuthRefresh: true,
  });
}

export async function googleCallback(payload: GoogleAuthRequest): Promise<TokenResponseData> {
  const data = await requestData<TokenResponseData>('/api/v1/auth/google/callback', {
    method: 'POST',
    body: payload,
    requiresAuth: false,
    skipAuthRefresh: true,
  });
  tokenStorage.setTokens({
    access_token: data.access_token,
    refresh_token: data.refresh_token,
  });
  return data;
}

export async function requestPasswordReset(
  payload: PasswordResetRequest
): Promise<PasswordResetRequestResponse> {
  return requestEnvelope<PasswordResetRequestResponse>('/api/v1/auth/password-reset/request', {
    method: 'POST',
    body: payload,
    requiresAuth: false,
    skipAuthRefresh: true,
  });
}

export async function confirmPasswordReset(
  payload: PasswordResetConfirmRequest
): Promise<PasswordResetConfirmResponse> {
  return requestEnvelope<PasswordResetConfirmResponse>('/api/v1/auth/password-reset/confirm', {
    method: 'POST',
    body: payload,
    requiresAuth: false,
    skipAuthRefresh: true,
  });
}
