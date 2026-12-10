export interface RegisterRequest {
  email: string;
  password: string;
  full_name: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RefreshRequest {
  refresh_token: string;
}

export interface LogoutRequest {
  refresh_token: string;
}

export interface GoogleAuthRequest {
  code: string;
  state?: string | null;
}

export interface PasswordResetRequest {
  email: string;
}

export interface PasswordResetConfirmRequest {
  email: string;
  token: string;
  new_password: string;
}

export interface UserData {
  id: string;
  email: string;
  full_name: string;
  role: string;
  current_plan_code: string;
  is_active: boolean;
  is_email_verified: boolean;
  created_at: string;
  display_name?: string | null;
  avatar_url?: string | null;
}

export interface TokenResponseData {
  access_token: string;
  refresh_token: string;
  token_type?: string;
  user: UserData;
}

export interface RefreshTokenData {
  access_token: string;
  token_type?: string;
  refresh_token?: string | null;
}

export interface GoogleLoginUrlData {
  url: string;
}

export interface RegisterResponse {
  success?: boolean;
  data: UserData;
  message?: string;
  dev_otp?: string | null;
}

export interface VerifyOtpRequest {
  email: string;
  otp: string;
}

export interface ResendOtpRequest {
  email: string;
}

export interface ResendOtpResponse {
  success?: boolean;
  data?: Record<string, unknown>;
  message?: string;
  dev_otp?: string | null;
}

export interface TokenResponse {
  success?: boolean;
  data: TokenResponseData;
  message?: string;
}

export interface RefreshTokenResponse {
  success?: boolean;
  data: RefreshTokenData;
  message?: string;
}

export interface LogoutResponse {
  success?: boolean;
  data?: Record<string, unknown>;
  message?: string;
}

export interface UserMeResponse {
  success?: boolean;
  data: UserData;
  message?: string;
}

export interface GoogleLoginUrlResponse {
  success?: boolean;
  data: GoogleLoginUrlData;
  message?: string;
}

export interface PasswordResetRequestResponse {
  success?: boolean;
  data?: Record<string, unknown>;
  message?: string;
  dev_token?: string | null;
}

export interface PasswordResetConfirmResponse {
  success?: boolean;
  data?: Record<string, unknown>;
  message?: string;
}
