import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'
import AccountView from '../views/AccountView.vue'
import AppView from '../views/AppView.vue'
import { can, loadSession } from '../auth/session'
import SetPasswordView from '../views/SetPasswordView.vue'
import ForgotPasswordView from '../views/ForgotPasswordView.vue'
import CheckHistoryView from '../views/CheckHistoryView.vue'
import CheckDetailsView from '../views/CheckDetailsView.vue'
import MembersView from '../views/MembersView.vue'
import ApiTokensView from '../views/ApiTokensView.vue'


const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', component: HomeView },
    { path: '/login', component: AccountView, meta: { guestOnly: true } },
    { path: '/register', component: AccountView, props: { register: true } },
    { path: '/set-password', component: SetPasswordView },
    { path: '/forgot-password', component: ForgotPasswordView },
    { path: '/reset-password', name: 'reset-password', component: SetPasswordView, props: { recovery: true } },
    { path: '/app', component: AppView, meta: { requiresAuth: true } },
    {
      path: '/app/recent-check',
      name: 'recent-check-details',
      component: CheckDetailsView,
      props: { recent: true },
      meta: { requiresAuth: true, permission: 'run_checks' },
    },
    { path: '/app/checks', name: 'check-history', component: CheckHistoryView, meta: { requiresAuth: true, permission: 'review_checks' } },
    { path: '/app/checks/:id', name: 'check-details', component: CheckDetailsView, meta: { requiresAuth: true, permission: 'review_checks' } },
    { path: '/app/users', name: 'organization-users', component: MembersView, meta: { requiresAuth: true, permission: 'manage_members' } },
    { path: '/app/system-users', name: 'system-users', component: MembersView, props: { system: true }, meta: { requiresAuth: true, permission: 'view_system_users' } },
    { path: '/app/api-tokens', name: 'api-tokens', component: ApiTokensView, meta: { requiresAuth: true, permission: 'manage_api_tokens' } },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

// BIZ-32: protected pages need a session; logged-in users skip the login page.
router.beforeEach(async (to) => {
  if (to.meta.requiresAuth) {
    // Always ask the backend, so an expired session is noticed immediately.
    const user = await loadSession({ force: true })
    if (!user) return { path: '/login', query: { redirect: to.fullPath } }
    if (to.meta.permission && !can(to.meta.permission, user)) return { path: '/app' }
  } else if (to.meta.guestOnly) {
    const user = await loadSession()
    if (user) return '/app'
  }
})

export default router
