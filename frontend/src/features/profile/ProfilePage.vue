<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { Save, AlertCircle, RefreshCw } from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Input from '../../components/ui/Input.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useUIStore } from '../../stores/ui';
import { useCurrentSubscription } from '../pricing/composables';
import { useMyProfile, useUpdateProfilePut } from './composables';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/edusenseAssets';

const { data: currentSubscription } = useCurrentSubscription();
const isProSubscribed = computed(() =>
  Boolean(
    currentSubscription.value &&
      currentSubscription.value.is_active &&
      currentSubscription.value.plan_code === 'pro' &&
      currentSubscription.value.id
  )
);

const uiStore = useUIStore();

const { data: profileData, isLoading, isError, refetch } = useMyProfile();
const putMutation = useUpdateProfilePut();

const fullName = ref('');
const displayName = ref('');
const phoneNumber = ref('');
const university = ref('');
const major = ref('');
const academicYear = ref<string>('3');

watch(
  profileData,
  (profile) => {
    if (profile) {
      fullName.value = profile.full_name || '';
      displayName.value = profile.display_name || '';
      phoneNumber.value = profile.phone_number || '';
      university.value = profile.university || '';
      major.value = profile.major || '';
      academicYear.value =
        profile.academic_year != null ? String(profile.academic_year) : '3';
    }
  },
  { immediate: true }
);

const identityName = computed(
  () =>
    displayName.value.trim() ||
    profileData.value?.display_name ||
    fullName.value.trim() ||
    profileData.value?.full_name ||
    'Học viên EduSense'
);

// Lưu toàn bộ hồ sơ qua PUT /users/profile/me
const handleSavePut = () => {
  putMutation.mutate(
    {
      full_name: fullName.value.trim() || null,
      display_name: displayName.value.trim() || null,
      phone_number: phoneNumber.value.trim() || null,
      university: university.value.trim() || null,
      major: major.value.trim() || null,
      academic_year: academicYear.value ? Number(academicYear.value) : null,
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Cập nhật thành công',
          description: 'Thông tin hồ sơ cá nhân của bạn đã được lưu.',
          variant: 'success',
        });
      },
      onError: () => {
        uiStore.addToast({
          title: 'Cập nhật thất bại',
          description: 'Không thể lưu hồ sơ cá nhân lúc này. Vui lòng thử lại.',
          variant: 'error',
        });
      },
    }
  );
};
</script>

<template>
  <div class="space-y-6 max-w-6xl mx-auto">
    <!-- Header -->
    <div
      class="bg-white p-6 rounded-3xl border border-[#E5E7EB] shadow-2xs flex items-center justify-between"
    >
      <div>
        <h1 class="text-xl sm:text-2xl font-extrabold text-[#334155]">Hồ sơ cá nhân</h1>
        <p class="text-xs sm:text-sm text-[#64748B] mt-0.5">
          Quản lý thông tin tài khoản, số điện thoại và lĩnh vực tự học trực tuyến của bạn.
        </p>
      </div>

      <Badge :variant="isProSubscribed ? 'primary' : 'lavender'">
        {{ isProSubscribed ? 'Gói Pro' : 'Gói Miễn Phí' }}
      </Badge>
    </div>

    <!-- State 1: Loading -->
    <Card v-if="isLoading" class="p-8 space-y-4 rounded-3xl">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <Skeleton class-name="h-12 w-full rounded-xl" />
        <Skeleton class-name="h-12 w-full rounded-xl" />
      </div>
      <Skeleton class-name="h-12 w-full rounded-xl" />
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <Skeleton class-name="h-12 w-full rounded-xl" />
        <Skeleton class-name="h-12 w-full rounded-xl" />
      </div>
    </Card>

    <!-- State 2: Error -->
    <Card
      v-if="isError && !isLoading"
      class="p-8 text-center space-y-3 border-red-200 bg-red-50/40 rounded-3xl"
    >
      <AlertCircle class="w-10 h-10 text-[#EF4444] mx-auto" />
      <h2 class="text-base font-bold text-[#334155]">Không thể tải hồ sơ cá nhân</h2>
      <p class="text-xs text-[#64748B]">
        Đã xảy ra lỗi khi tải thông tin hồ sơ từ hệ thống. Vui lòng thử lại.
      </p>
      <div>
        <Button variant="primary" size="sm" @click="refetch()">
          <template #leftIcon>
            <RefreshCw class="w-4 h-4" />
          </template>
          Thử tải lại
        </Button>
      </div>
    </Card>

    <!-- State 3 & 4: Minimalist 2-Column Bento Profile Workspace -->
    <div
      v-if="!isLoading && !isError && profileData"
      class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start"
    >
      <!-- Left 4 Cols: Learner Identity Card -->
      <Card class="lg:col-span-4 p-6 rounded-3xl space-y-4 text-center">
        <div
          class="w-24 h-24 rounded-3xl overflow-hidden mx-auto border border-[#7C3AED]/20 shadow-xs"
        >
          <img
            :src="EDUSENSE_3D_ASSETS.hero"
            alt="Hồ sơ người học EduSense"
            class="w-full h-full object-cover"
          />
        </div>

        <div>
          <h2 class="text-base font-extrabold text-[#334155]">
            {{ identityName }}
          </h2>
          <p class="text-xs text-[#64748B] font-mono mt-0.5 truncate">
            {{ profileData.email }}
          </p>
        </div>

        <div class="pt-3 border-t border-[#E5E7EB] text-left space-y-2 text-xs">
          <div class="flex items-center justify-between">
            <span class="text-[#64748B]">Chuyên môn:</span>
            <span class="font-bold text-[#334155] truncate max-w-[140px]">
              {{ major || 'Tự học trực tuyến' }}
            </span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-[#64748B]">Hình thức:</span>
            <span class="font-bold text-[#7C3AED]">100% Trực tuyến</span>
          </div>
        </div>
      </Card>

      <!-- Right 8 Cols: Profile Form -->
      <Card class="lg:col-span-8 p-6 sm:p-8 rounded-3xl">
        <form class="space-y-4" @submit.prevent="handleSavePut">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              v-model="fullName"
              label="Họ và tên *"
              required
            />

            <Input
              v-model="displayName"
              label="Tên hiển thị"
              placeholder="VD: Minh Nguyễn"
            />
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              :model-value="profileData.email"
              label="Địa chỉ Email"
              type="email"
              disabled
              helper-text="Email tài khoản không thể chỉnh sửa."
            />

            <Input
              v-model="phoneNumber"
              label="Số điện thoại"
              type="tel"
              placeholder="VD: 0901234567"
            />
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-12 gap-4 items-start">
            <div class="sm:col-span-5">
              <Input
                v-model="university"
                label="Trường / Đơn vị"
                placeholder="VD: Đại học Quốc gia TP.HCM"
              />
            </div>

            <div class="sm:col-span-5">
              <Input
                v-model="major"
                label="Chuyên ngành"
                placeholder="VD: Khoa học Máy tính"
              />
            </div>

            <div class="sm:col-span-2">
              <Input
                v-model="academicYear"
                label="Năm học"
                type="number"
                :min="1"
                :max="10"
                placeholder="VD: 3"
              />
            </div>
          </div>

          <div class="pt-4 border-t border-[#E5E7EB] flex items-center justify-between gap-3">
            <span class="text-xs text-[#94A3B8]">
              Cập nhật lần cuối:{{ ' ' }}
              {{ new Date(profileData.updated_at).toLocaleDateString('vi-VN') }}
            </span>

            <Button
              type="submit"
              variant="primary"
              :is-loading="putMutation.isPending.value"
            >
              <template #leftIcon>
                <Save class="w-4 h-4" />
              </template>
              Lưu thay đổi
            </Button>
          </div>
        </form>
      </Card>
    </div>
  </div>
</template>
