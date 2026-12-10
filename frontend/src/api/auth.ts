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
  RegisterResponse,
  ResendOtpRequest,
  ResendOtpResponse,
  TokenResponseData,
  UserData,
  VerifyOtpRequest,
} from '../types';
import { requestData, requestEnvelope } from './httpClient';
import { tokenStorage } from './tokenStorage';

export async function register(payload: RegisterRequest): Promise<RegisterResponse> {
  return requestEnvelope<RegisterResponse>('/api/v1/auth/register', {
    method: 'POST',
    body: payload,
    requiresAuth: false,
    skipAuthRefresh: true,
  });
}

export async function verifyOtp(payload: VerifyOtpRequest): Promise<RegisterResponse> {
  return requestEnvelope<RegisterResponse>('/api/v1/auth/verify-otp', {
    method: 'POST',
    body: payload,
    requiresAuth: false,
    skipAuthRefresh: true,
  });
}

export async function resendOtp(payload: ResendOtpRequest): Promise<ResendOtpResponse> {
  return requestEnvelope<ResendOtpResponse>('/api/v1/auth/resend-otp', {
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

export async function changePassword(payload: {
  current_password: string;
  new_password: string;
}): Promise<PasswordResetConfirmResponse> {
  const res = await requestEnvelope<PasswordResetConfirmResponse>('/api/v1/auth/change-password', {
    method: 'POST',
    body: payload,
  });
  const data = (res as { data?: { access_token?: string; refresh_token?: string } }).data;
  if (data?.access_token) {
    tokenStorage.setTokens({
      access_token: data.access_token,
      refresh_token: data.refresh_token ?? null,
    });
  }
  return res;
}

export async function getGoogleAuthUrl(params?: { state?: string | null }): Promise<GoogleLoginUrlData> {
  return requestData<GoogleLoginUrlData>('/api/v1/auth/google/url', {
    method: 'GET',
    query: { state: params?.state },
    requiresAuth: false,
    skipAuthRefresh: true,
    credentials: 'include',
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
    credentials: 'include',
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
