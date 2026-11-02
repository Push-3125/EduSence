<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime, initials } from '@/utils/format'

const toast = useToast()
const auth = useAuthStore()

const { data, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/users/profile/me', 'get')
  return response.data
})

const form = reactive({ full_name: '', display_name: '', phone_number: '', university: '', major: '', academic_year: '', avatar_url: '' })
const saving = ref(false)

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
  <section class="card mb-6 flex flex-wrap items-center justify-between gap-3 !p-8">
    <div>
      <p class="mb-1 text-xs font-semibold tracking-wide text-ink-2 uppercase">Cài đặt tài khoản › <span class="text-primary">Hồ sơ</span></p>
      <h1 class="text-3xl font-bold">Hồ sơ cá nhân</h1>
      <p class="mt-1 text-ink-2">Quản lý thông tin tài khoản và học tập của bạn</p>
    </div>
    <span class="chip" :class="auth.user?.is_email_verified ? 'chip-success' : 'chip-muted'">
      {{ auth.user?.is_email_verified ? 'Email đã xác thực' : 'Email chưa xác thực' }}
    </span>
  </section>

  <AsyncState :loading="loading" :error="error" :rows="4" @retry="run">
    <section v-if="data" class="card grid gap-8 !p-8 md:grid-cols-[240px_1fr]">
      <div class="text-center">
        <img v-if="form.avatar_url" :src="form.avatar_url" alt="Ảnh đại diện" class="mx-auto size-32 rounded-full object-cover ring-4 ring-primary" />
        <span v-else class="mx-auto flex size-32 items-center justify-center rounded-full bg-primary-tint text-4xl font-semibold text-primary-strong">{{ initials(form.full_name) }}</span>
        <p class="mt-4 text-lg font-semibold">{{ form.full_name }}</p>
        <p class="text-sm text-ink-2">{{ form.major || 'Chưa có chuyên ngành' }}</p>
        <div class="mt-6 text-left">
          <div class="mb-1.5 flex justify-between text-xs"><span class="text-ink-2">Độ hoàn thiện hồ sơ</span><span class="font-semibold text-primary">{{ Math.round(completion) }}%</span></div>
          <ProgressBar :value="completion" label="Độ hoàn thiện hồ sơ" />
        </div>
      </div>

      <form class="grid content-start gap-4 sm:grid-cols-2" @submit.prevent="save">
        <div>
          <label class="field-label" for="profile-name">Họ và tên</label>
          <input id="profile-name" v-model="form.full_name" class="field-input" maxlength="150" required />
        </div>
        <div>
          <label class="field-label" for="profile-email">Email (không thể sửa)</label>
          <input id="profile-email" :value="data.email" class="field-input" disabled />
        </div>
        <div>
          <label class="field-label" for="profile-display">Tên hiển thị</label>
          <input id="profile-display" v-model="form.display_name" class="field-input" />
        </div>
        <div>
          <label class="field-label" for="profile-phone">Số điện thoại</label>
          <input id="profile-phone" v-model="form.phone_number" class="field-input" type="tel" autocomplete="tel" />
        </div>
        <div>
          <label class="field-label" for="profile-university">Trường</label>
          <input id="profile-university" v-model="form.university" class="field-input" />
        </div>
        <div>
          <label class="field-label" for="profile-major">Chuyên ngành</label>
          <input id="profile-major" v-model="form.major" class="field-input" placeholder="Kỹ thuật phần mềm" />
        </div>
        <div>
          <label class="field-label" for="profile-year">Năm học (1-10)</label>
          <input id="profile-year" v-model="form.academic_year" class="field-input" type="number" min="1" max="10" />
        </div>
        <div>
          <label class="field-label" for="profile-avatar">Đường dẫn ảnh đại diện</label>
          <input id="profile-avatar" v-model="form.avatar_url" class="field-input" type="url" placeholder="https://" />
        </div>
        <div class="flex flex-wrap items-center justify-between gap-3 sm:col-span-2">
          <p class="flex items-center gap-1 text-sm text-ink-2"><AppIcon name="verified_user" :size="18" class="text-primary" />Thay đổi lần cuối: {{ formatDateTime(data.updated_at) }}</p>
          <button type="submit" class="btn btn-primary min-h-12" :disabled="saving">
            <AppIcon name="check_circle" :size="20" />
            {{ saving ? 'Đang lưu...' : 'Lưu thay đổi' }}
          </button>
        </div>
      </form>
    </section>
  </AsyncState>
</template>
