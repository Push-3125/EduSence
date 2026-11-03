<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import IconField from '@/components/common/IconField.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import SettingsHeader from '@/components/common/SettingsHeader.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { extractFieldErrors, formatDate, formatTime, initials } from '@/utils/format'

const toast = useToast()
const auth = useAuthStore()

const { data, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/users/profile/me', 'get')
  return response.data
})

const form = reactive({
  full_name: '',
  display_name: '',
  phone_number: '',
  university: '',
  major: '',
  academic_year: '',
  avatar_url: '',
})
const saving = ref(false)
const avatarInput = ref<HTMLInputElement | null>(null)
const fieldErrors = ref<Record<string, string>>({})

watch(data, (profile) => {
  if (!profile) return
  Object.assign(form, {
    full_name: profile.full_name,
    display_name: profile.display_name ?? '',
    phone_number: profile.phone_number ?? '',
    university: profile.university ?? '',
    major: profile.major ?? '',
    academic_year: profile.academic_year ? String(profile.academic_year) : '',
    avatar_url: profile.avatar_url ?? '',
  })
})

const completion = computed(() => {
  const values = Object.values(form)
  return (values.filter(Boolean).length / values.length) * 100
})

async function save(): Promise<void> {
  saving.value = true
  fieldErrors.value = {}
  try {
    const response = await apiRequest('/api/v1/users/profile/me', 'patch', {
      body: {
        full_name: form.full_name,
        display_name: form.display_name || null,
        phone_number: form.phone_number || null,
        university: form.university || null,
        major: form.major || null,
        academic_year: form.academic_year ? Number(form.academic_year) : null,
        avatar_url: form.avatar_url || null,
      },
    })
    data.value = response.data
    if (auth.user) auth.user = { ...auth.user, full_name: response.data.full_name, avatar_url: response.data.avatar_url }
    toast.success('Đã lưu thay đổi.')
  } catch (caught) {
    fieldErrors.value = extractFieldErrors(caught)
    toast.error(caught)
  } finally {
    saving.value = false
  }
}

onMounted(run)
</script>

<template>
  <SettingsHeader crumb="Hồ sơ" title="Hồ sơ cá nhân" description="Quản lý thông tin tài khoản và học tập của bạn">
    <span class="chip py-1.5">
      <span class="size-2 rounded-full" :class="auth.user?.is_email_verified ? 'bg-success' : 'bg-ink-3'" />
      {{ auth.user?.is_email_verified ? 'Tài khoản đã xác thực email' : 'Email chưa xác thực' }}
    </span>
  </SettingsHeader>

  <AsyncState :loading="loading" :error="error" :rows="4" @retry="run">
    <section v-if="data" class="card grid gap-6 md:grid-cols-[260px_1fr]">
      <div class="rounded-2xl border-2 border-line bg-muted/40 p-5 text-center">
        <div class="relative mx-auto w-fit rounded-full p-1.5 ring-4 ring-primary/30">
          <img
            v-if="form.avatar_url"
            :src="form.avatar_url"
            alt="Ảnh đại diện"
            width="112"
            height="112"
            class="size-28 rounded-full object-cover"
          />
          <span
            v-else
            class="flex size-28 items-center justify-center rounded-full bg-primary text-3xl font-extrabold text-on-primary shadow-[0_4px_0_0_#3A12A8]"
          >
            {{ initials(form.full_name) }}
          </span>
          <button
            type="button"
            class="btn-icon btn-icon-sm absolute right-0 bottom-0 bg-primary text-on-primary shadow-cta"
            aria-label="Đổi đường dẫn ảnh đại diện"
            @click="avatarInput?.focus()"
          >
            <AppIcon name="photo_camera" :size="16" />
          </button>
        </div>
        <p class="mt-3 text-base font-extrabold text-ink">{{ form.full_name }}</p>
        <p class="text-xs font-medium text-ink-2">Mã học viên: Chưa khả dụng</p>
        <div class="mt-3 flex flex-wrap justify-center gap-3 text-xs font-bold">
          <span class="text-primary">{{ form.university || 'Chưa có trường' }}</span>
          <span class="flex items-center gap-1 text-success">
            <span class="size-2 rounded-full bg-success" />
            {{ auth.user?.is_active === false ? 'Đã khóa' : 'Đang hoạt động' }}
          </span>
        </div>
        <div class="mt-5 text-left">
          <div class="mb-1.5 flex justify-between text-xs font-bold tabular-nums">
            <span class="text-ink-2">Độ hoàn thiện hồ sơ</span>
            <span class="font-extrabold text-primary">{{ Math.round(completion) }}%</span>
          </div>
          <ProgressBar :value="completion" label="Độ hoàn thiện hồ sơ" />
          <p class="mt-1.5 text-xs font-medium text-ink-2">Bổ sung đủ thông tin để hồ sơ của bạn hoàn thiện hơn</p>
        </div>
      </div>

      <form class="grid content-start gap-4 sm:grid-cols-2" @submit.prevent="save">
        <IconField id="profile-name" label="Họ và tên" icon="badge" :error="fieldErrors.full_name">
          <input id="profile-name" v-model="form.full_name" class="field-input" maxlength="150" required />
        </IconField>
        <IconField id="profile-email" label="Email (Không thể sửa)" icon="lock">
          <input id="profile-email" :value="data.email" class="field-input" disabled />
        </IconField>
        <IconField id="profile-major" label="Chuyên ngành" icon="school" :error="fieldErrors.major">
          <input id="profile-major" v-model="form.major" class="field-input" placeholder="Kỹ thuật phần mềm" />
        </IconField>
        <IconField id="profile-university" label="Trường" icon="account_balance" :error="fieldErrors.university">
          <input id="profile-university" v-model="form.university" class="field-input" />
        </IconField>
        <IconField id="profile-display" label="Tên hiển thị" icon="person" :error="fieldErrors.display_name">
          <input id="profile-display" v-model="form.display_name" class="field-input" />
        </IconField>
        <IconField id="profile-phone" label="Số điện thoại" icon="call" :error="fieldErrors.phone_number">
          <input id="profile-phone" v-model="form.phone_number" class="field-input" type="tel" autocomplete="tel" />
        </IconField>
        <IconField id="profile-year" label="Năm học (1-10)" icon="calendar_month" :error="fieldErrors.academic_year">
          <input id="profile-year" v-model="form.academic_year" class="field-input" type="number" min="1" max="10" />
        </IconField>
        <IconField id="profile-avatar" label="Đường dẫn ảnh đại diện" icon="image" :error="fieldErrors.avatar_url">
          <input id="profile-avatar" ref="avatarInput" v-model="form.avatar_url" class="field-input" type="url" placeholder="https://" />
        </IconField>
        <div class="sm:col-span-2">
          <IconField id="profile-code" label="Mã học viên" icon="pin">
            <input id="profile-code" class="field-input" value="Chưa khả dụng" disabled />
          </IconField>
        </div>
        <div class="flex flex-wrap items-center justify-between gap-3 pt-2 sm:col-span-2">
          <p class="flex items-center gap-1 text-xs text-ink-2">
            <AppIcon name="verified_user" :size="16" class="text-primary" />
            Thay đổi lần cuối lúc {{ formatTime(data.updated_at) }} - {{ formatDate(data.updated_at) }}
          </p>
          <button type="submit" class="btn btn-primary" :disabled="saving">
            <AppIcon name="check_circle" :size="18" />{{ saving ? 'Đang lưu...' : 'Lưu thay đổi' }}
          </button>
        </div>
      </form>
    </section>
  </AsyncState>
</template>
