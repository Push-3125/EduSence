import './assets/main.css'

import { createApp } from 'vue'
import { createPinia } from 'pinia'

import App from './App.vue'
import router from './router'
import { setSessionExpiredHandler } from './api/client'
import { useAppearanceStore } from './stores/appearance'
import { useAuthStore } from './stores/auth'

const app = createApp(App)

app.use(createPinia())
useAppearanceStore().init()

setSessionExpiredHandler(() => {
  useAuthStore().clearSession()
  // Re-run the guards so a protected page redirects to login.
  void router.replace(router.currentRoute.value.fullPath)
})

app.use(router)

app.mount('#app')
