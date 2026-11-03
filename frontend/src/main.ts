import './assets/main.css'

import { createApp } from 'vue'
import { createPinia } from 'pinia'

import App from './App.vue'
import router from './router'
import { setSessionExpiredHandler } from './api/client'
import { useToast } from './composables/useToast'
import { useAppearanceStore } from './stores/appearance'
import { useAuthStore } from './stores/auth'

const app = createApp(App)

app.use(createPinia())
useAppearanceStore().init()

function handleSessionEnded(notify = true): void {
  const auth = useAuthStore()
  const wasAuthenticated = auth.isAuthenticated
  auth.clearSession()
  if (notify && wasAuthenticated) {
    useToast().error('Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.')
  }
  const current = router.currentRoute.value
  if (current.meta.requiresAuth || current.meta.requiresAdmin) {
    void router.replace({ name: 'login', query: { redirect: current.fullPath } })
  }
}

setSessionExpiredHandler(() => handleSessionEnded(true))

if (typeof window !== 'undefined') {
  window.addEventListener('storage', (event) => {
    if (event.key === 'edusense.refresh_token' && event.newValue === null) {
      handleSessionEnded(false)
    }
  })
}

app.use(router)

app.mount('#app')
