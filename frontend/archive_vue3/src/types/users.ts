export interface ProfileData {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  display_name?: string | null;
  avatar_url?: string | null;
  phone_number?: string | null;
  university?: string | null;
  major?: string | null;
  academic_year?: number | null;
  created_at: string;
  updated_at: string;
}

export interface UpdateProfileRequest {
  full_name?: string | null;
  display_name?: string | null;
  avatar_url?: string | null;
  phone_number?: string | null;
  university?: string | null;
  major?: string | null;
  academic_year?: number | null;
}

export interface ProfileResponse {
  success?: boolean;
  data: ProfileData;
  message?: string;
}
