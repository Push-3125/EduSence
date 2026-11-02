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
import { formatTime, formatDate, initials } from '@/utils/format'

const toast = useToast()
const auth = useAuthStore()

const { data, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/users/profile/me', 'get')
  return response.data
})

const form = reactive({ full_name: '', display_name: '', phone_number: '', university: '', major: '', academic_year: '', avatar_url: '' })
const saving = ref(false)
const avatarInput = ref<HTMLInputElement | null>(null)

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
    toast.error(caught)
  } finally {
    saving.value = false
  }
}

onMounted(run)
</script>

<template>
  <SettingsHeader crumb="Hồ sơ" title="Hồ sơ cá nhân" description="Quản lý thông tin tài khoản và học tập của bạn">
    <span class="chip self-end !bg-card py-1.5 !text-ink-2 shadow-card">
      <span class="size-2 rounded-full" :class="auth.user?.is_email_verified ? 'bg-success' : 'bg-ink-3'" />
      {{ auth.user?.is_email_verified ? 'Tài khoản đã xác thực email' : 'Email chưa xác thực' }}
    </span>
  </SettingsHeader>

  <AsyncState :loading="loading" :error="error" :rows="4" @retry="run">
    <section v-if="data" class="card relative grid gap-8 overflow-hidden !p-8 md:grid-cols-[280px_1fr]">
      <div class="pointer-events-none absolute -top-10 -right-10 size-64 rounded-full bg-primary-soft/70 blur-3xl" aria-hidden="true" />
      <div class="relative text-center">
        <div class="relative mx-auto w-fit rounded-full p-1 ring-4 ring-primary">
          <img v-if="form.avatar_url" :src="form.avatar_url" alt="Ảnh đại diện" class="size-32 rounded-full object-cover" />
          <span v-else class="flex size-32 items-center justify-center rounded-full bg-primary-tint text-4xl font-semibold text-primary-strong">{{ initials(form.full_name) }}</span>
          <button type="button" class="btn-icon absolute right-0 bottom-0 !bg-primary !text-on-primary shadow-cta" aria-label="Đổi đường dẫn ảnh đại diện" @click="avatarInput?.focus()"><AppIcon name="photo_camera" :size="20" /></button>
        </div>
        <p class="mt-4 text-xl font-semibold">{{ form.full_name }}</p>
        <p class="text-sm text-ink-2">Mã học viên: Chưa khả dụng</p>
        <div class="mt-4 flex flex-wrap justify-center gap-4 text-sm font-medium">
          <span class="text-primary">{{ form.university || 'Chưa có trường' }}</span>
          <span class="flex items-center gap-1 text-success"><span class="size-1.5 rounded-full bg-success" />{{ auth.user?.is_active === false ? 'Đã khóa' : 'Đang hoạt động' }}</span>
        </div>
        <div class="mt-6 text-left">
          <div class="mb-1.5 flex justify-between text-xs"><span class="text-ink-2">Độ hoàn thiện hồ sơ</span><span class="font-semibold text-primary">{{ Math.round(completion) }}%</span></div>
          <ProgressBar :value="completion" label="Độ hoàn thiện hồ sơ" />
          <p class="mt-1.5 text-xs text-ink-2">Bổ sung đủ thông tin để hồ sơ của bạn hoàn thiện hơn</p>
        </div>
      </div>

      <form class="relative grid content-start gap-4 sm:grid-cols-2" @submit.prevent="save">
        <IconField id="profile-name" label="Họ và tên" icon="badge">
          <input id="profile-name" v-model="form.full_name" class="field-input" maxlength="150" required />
        </IconField>
        <IconField id="profile-email" label="Email (Không thể sửa)" icon="lock">
          <input id="profile-email" :value="data.email" class="field-input" disabled />
        </IconField>
        <IconField id="profile-major" label="Chuyên ngành" icon="school">
          <input id="profile-major" v-model="form.major" class="field-input" placeholder="Kỹ thuật phần mềm" />
        </IconField>
        <IconField id="profile-university" label="Trường" icon="account_balance">
          <input id="profile-university" v-model="form.university" class="field-input" />
        </IconField>
        <IconField id="profile-display" label="Tên hiển thị" icon="person">
          <input id="profile-display" v-model="form.display_name" class="field-input" />
        </IconField>
        <IconField id="profile-phone" label="Số điện thoại" icon="call">
          <input id="profile-phone" v-model="form.phone_number" class="field-input" type="tel" autocomplete="tel" />
        </IconField>
        <IconField id="profile-year" label="Năm học (1-10)" icon="calendar_month">
          <input id="profile-year" v-model="form.academic_year" class="field-input" type="number" min="1" max="10" />
        </IconField>
        <IconField id="profile-avatar" label="Đường dẫn ảnh đại diện" icon="image">
          <input id="profile-avatar" ref="avatarInput" v-model="form.avatar_url" class="field-input" type="url" placeholder="https://" />
        </IconField>
        <div class="sm:col-span-2">
          <IconField id="profile-code" label="Mã học viên" icon="pin">
            <input id="profile-code" class="field-input" value="Chưa khả dụng" disabled />
          </IconField>
        </div>
        <div class="flex flex-wrap items-center justify-between gap-3 pt-3 sm:col-span-2">
          <p class="flex items-center gap-1 text-sm text-ink-2"><AppIcon name="verified_user" :size="18" class="text-primary" />Thay đổi lần cuối lúc {{ formatTime(data.updated_at) }} - {{ formatDate(data.updated_at) }}</p>
          <button type="submit" class="btn btn-primary min-h-12" :disabled="saving">
            <AppIcon name="check_circle" :size="20" />
            {{ saving ? 'Đang lưu...' : 'Lưu thay đổi' }}
          </button>
        </div>
      </form>
    </section>
  </AsyncState>
</template>
