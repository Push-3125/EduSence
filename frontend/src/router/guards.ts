import type { RouteLocationRaw, RouteMeta } from 'vue-router'

declare module 'vue-router' {
  interface RouteMeta {
    requiresAuth?: boolean
    requiresAdmin?: boolean
    guestOnly?: boolean
  }
}

interface AccessState {
  isAuthenticated: boolean
  isAdmin: boolean
}

// Navigation convenience only: the backend enforces authorization on every endpoint.
export function resolveAccess(
  to: { path: string; meta: RouteMeta },
  state: AccessState,
): true | RouteLocationRaw {
  const needsAccount = to.meta.requiresAuth || to.meta.requiresAdmin
  if (needsAccount && !state.isAuthenticated) {
    return { name: 'login', query: { redirect: to.path } }
  }
  if (to.meta.requiresAdmin && !state.isAdmin) return { name: 'home' }
  if (to.meta.guestOnly && state.isAuthenticated) return { name: 'home' }
  return true
}
