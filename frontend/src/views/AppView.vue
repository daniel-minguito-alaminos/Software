<script setup>
import { can, currentUser } from '../auth/session'
import VatCheck from '../VatCheck.vue'
import { RouterLink } from 'vue-router'
import { t } from '../i18n'
</script>

<!-- Protected application page (BIZ-32). Only reachable with a valid session. -->

<template>
  <main class="app-page">
    <section aria-labelledby="app-title">
      <h1 id="app-title">{{ t('yourWorkspace') }}</h1>

      <p>
        {{ t('signedInAs') }}
        <strong>{{ currentUser?.email }}</strong
        >.
      </p>

      <nav class="actions" :aria-label="t('workspace')">
        <RouterLink v-if="can('review_checks')" class="button outline" :to="{ name: 'check-history' }">
          {{ t('checkHistory') }}
        </RouterLink>
        <RouterLink v-if="can('manage_members')" class="button outline" :to="{ name: 'organization-users' }">
          {{ t('organizationUsers') }}
        </RouterLink>
        <RouterLink v-if="can('view_system_users')" class="button outline" :to="{ name: 'system-users' }">
          {{ t('systemUsers') }}
        </RouterLink>
        <RouterLink v-if="can('manage_api_tokens')" class="button outline" :to="{ name: 'api-tokens' }">
          {{ t('apiTokens') }}
        </RouterLink>
      </nav>

      <VatCheck v-if="can('run_checks')" />
      <p v-if="!currentUser?.permissions?.length">{{ t('noWorkspacePermissions') }}</p>
    </section>
  </main>
</template>

<style scoped>
.app-page {
  min-height: calc(100svh - 76px);
  padding: 44px clamp(16px, 5vw, 72px);
  background: #eaf4fd;
}

section {
  max-width: 900px;
  border: 1px solid #c6d9ee;
  border-radius: 16px;
  padding: clamp(22px, 5vw, 40px);
  background: white;
  box-shadow: 0 18px 52px #17498214;
}

h1 {
  font-size: clamp(2rem, 5vw, 2.75rem);
}

strong {
  overflow-wrap: anywhere;
}
</style>