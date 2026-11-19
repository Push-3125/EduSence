import React, { useState, useEffect } from 'react';
import { Save, UserCheck, AlertCircle, RefreshCw } from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Skeleton } from '../../components/ui/Skeleton';
import { useAuthStore } from '../../stores/auth';
import { useUIStore } from '../../stores/ui';
import {
  useMyProfile,
  useUpdateProfilePut,
  useUpdateProfilePatch,
} from './hooks';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/EduSenseVisuals';

export const ProfilePage: React.FC = () => {
  const user = useAuthStore((state) => state.user);
  const addToast = useUIStore((state) => state.addToast);

  const { data: profileData, isLoading, isError, refetch } = useMyProfile();
  const putMutation = useUpdateProfilePut();
  const patchMutation = useUpdateProfilePatch();

  const [fullName, setFullName] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [university, setUniversity] = useState('');
  const [major, setMajor] = useState('');
  const [academicYear, setAcademicYear] = useState<string>('3');

  useEffect(() => {
    if (profileData) {
      setFullName(profileData.full_name || '');
      setDisplayName(profileData.display_name || '');
      setPhoneNumber(profileData.phone_number || '');
      setUniversity(profileData.university || '');
      setMajor(profileData.major || '');
      setAcademicYear(
        profileData.academic_year != null ? String(profileData.academic_year) : '3'
      );
    }
  }, [profileData]);

  // Lưu toàn bộ hồ sơ qua PUT /users/profile/me
  const handleSavePut = (e: React.FormEvent) => {
    e.preventDefault();
    putMutation.mutate(
      {
        full_name: fullName.trim() || null,
        display_name: displayName.trim() || null,
        phone_number: phoneNumber.trim() || null,
        university: university.trim() || null,
        major: major.trim() || null,
        academic_year: academicYear ? Number(academicYear) : null,
      },
      {
        onSuccess: () => {
          addToast({
            title: 'Cập nhật thành công',
            description: 'Thông tin hồ sơ cá nhân của bạn đã được lưu.',
            variant: 'success',
          });
        },
        onError: () => {
          addToast({
            title: 'Cập nhật thất bại',
            description: 'Không thể lưu hồ sơ cá nhân lúc này. Vui lòng thử lại.',
            variant: 'error',
          });
        },
      }
    );
  };

  // Cập nhật nhanh tên hiển thị qua PATCH /users/profile/me
  const handleQuickPatchDisplayName = () => {
    if (!displayName.trim()) return;
    patchMutation.mutate(
      {
        display_name: displayName.trim(),
      },
      {
        onSuccess: () => {
          addToast({
            title: 'Đã cập nhật tên hiển thị',
            description: `Tên hiển thị mới: "${displayName.trim()}".`,
            variant: 'success',
          });
        },
        onError: () => {
          addToast({
            title: 'Lỗi cập nhật nhanh',
            description: 'Không thể cập nhật tên hiển thị lúc này.',
            variant: 'error',
          });
        },
      }
    );
  };

  return (
    <div className="space-y-6 max-w-5xl mx-auto">
      {/* Header */}
      <div className="bg-white p-6 rounded-3xl border border-[#E5E7EB] shadow-2xs flex items-center justify-between">
        <div>
          <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155]">Hồ sơ cá nhân</h1>
          <p className="text-xs sm:text-sm text-[#64748B] mt-0.5">
            Quản lý thông tin tài khoản, số điện thoại và lĩnh vực tự học trực tuyến của bạn.
          </p>
        </div>

        <Badge variant={user?.current_plan_code === 'pro' ? 'primary' : 'neutral'}>
          {user?.current_plan_code === 'pro' ? 'Gói Pro' : 'Gói Miễn phí'}
        </Badge>
      </div>

      {/* State 1: Loading */}
      {isLoading && (
        <Card className="p-8 space-y-4 rounded-3xl">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Skeleton className="h-12 w-full rounded-xl" />
            <Skeleton className="h-12 w-full rounded-xl" />
          </div>
          <Skeleton className="h-12 w-full rounded-xl" />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Skeleton className="h-12 w-full rounded-xl" />
            <Skeleton className="h-12 w-full rounded-xl" />
          </div>
        </Card>
      )}

      {/* State 2: Error */}
      {isError && !isLoading && (
        <Card className="p-8 text-center space-y-3 border-red-200 bg-red-50/40 rounded-3xl">
          <AlertCircle className="w-10 h-10 text-[#EF4444] mx-auto" />
          <h2 className="text-base font-bold text-[#334155]">Không thể tải hồ sơ cá nhân</h2>
          <p className="text-xs text-[#64748B]">
            Đã xảy ra lỗi khi tải thông tin hồ sơ từ hệ thống. Vui lòng thử lại.
          </p>
          <div>
            <Button
              variant="primary"
              size="sm"
              leftIcon={<RefreshCw className="w-4 h-4" />}
              onClick={() => refetch()}
            >
              Thử tải lại
            </Button>
          </div>
        </Card>
      )}

      {/* State 3 & 4: Minimalist 2-Column Bento Profile Workspace */}
      {!isLoading && !isError && profileData && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left 4 Cols: Learner Identity Card */}
          <Card className="lg:col-span-4 p-6 rounded-3xl space-y-4 text-center">
            <div className="w-24 h-24 rounded-3xl overflow-hidden mx-auto border border-[#7C3AED]/20 shadow-xs">
              <img
                src={EDUSENSE_3D_ASSETS.hero}
                alt="Hồ sơ người học EduSense"
                className="w-full h-full object-cover"
              />
            </div>

            <div>
              <h2 className="text-base font-extrabold text-[#334155]">
                {fullName || profileData.full_name || 'Học viên EduSense'}
              </h2>
              <p className="text-xs text-[#64748B] font-mono mt-0.5 truncate">
                {profileData.email}
              </p>
            </div>

            <div className="pt-3 border-t border-[#E5E7EB] text-left space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-[#64748B]">Chuyên môn:</span>
                <span className="font-bold text-[#334155] truncate max-w-[140px]">
                  {major || 'Tự học trực tuyến'}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-[#64748B]">Hình thức:</span>
                <span className="font-bold text-[#7C3AED]">100% Trực tuyến</span>
              </div>
            </div>
          </Card>

          {/* Right 8 Cols: Profile Form */}
          <Card className="lg:col-span-8 p-6 sm:p-8 rounded-3xl">
            <form onSubmit={handleSavePut} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Input
                  label="Họ và tên *"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />

                <div className="space-y-1.5">
                  <Input
                    label="Tên hiển thị"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="VD: Minh Nguyễn"
                  />
                  <div className="flex justify-end">
                    <button
                      type="button"
                      onClick={handleQuickPatchDisplayName}
                      disabled={patchMutation.isPending}
                      className="text-[11px] font-semibold text-[#7C3AED] hover:text-[#6D28D9] inline-flex items-center gap-1 cursor-pointer"
                    >
                      <UserCheck className="w-3.5 h-3.5" />
                      <span>Lưu nhanh tên hiển thị</span>
                    </button>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Input
                  label="Địa chỉ Email"
                  type="email"
                  value={profileData.email}
                  disabled
                  helperText="Email tài khoản không thể chỉnh sửa."
                />

                <Input
                  label="Số điện thoại"
                  type="tel"
                  value={phoneNumber}
                  onChange={(e) => setPhoneNumber(e.target.value)}
                  placeholder="VD: 0901234567"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <Input
                  label="Đơn vị / Nền tảng học tập"
                  value={university}
                  onChange={(e) => setUniversity(e.target.value)}
                  placeholder="VD: Tự học trực tuyến"
                />

                <Input
                  label="Lĩnh vực / Chuyên môn quan tâm"
                  value={major}
                  onChange={(e) => setMajor(e.target.value)}
                  placeholder="VD: Khoa học Máy tính & Phần mềm"
                />

                <Input
                  label="Cấp độ / Năm kinh nghiệm"
                  type="number"
                  min={1}
                  max={20}
                  value={academicYear}
                  onChange={(e) => setAcademicYear(e.target.value)}
                  placeholder="VD: 3"
                />
              </div>

              <div className="pt-4 border-t border-[#E5E7EB] flex items-center justify-between gap-3">
                <span className="text-xs text-[#94A3B8]">
                  Cập nhật lần cuối:{' '}
                  {new Date(profileData.updated_at).toLocaleDateString('vi-VN')}
                </span>

                <Button
                  type="submit"
                  variant="primary"
                  isLoading={putMutation.isPending}
                  leftIcon={<Save className="w-4 h-4" />}
                >
                  Lưu thay đổi
                </Button>
              </div>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
};
