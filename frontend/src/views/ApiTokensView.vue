<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { request } from '../api/auth'
import { clearValidationMessage, formatDate, localizeValidationMessage, t } from '../i18n'

const tokens = ref([])
const name = ref('')
const expiry = ref('')
const newToken = ref('')
const error = ref('')
const busy = ref(true)
const statusLabels = { active: 'memberActive', expired: 'tokenExpired', revoked: 'tokenRevoked' }

async function run(action) {
  busy.value = true
  error.value = ''
  try {
    await action()
  } catch (err) {
    error.value = err.messageKey ?? 'genericError'
  } finally {
    busy.value = false
  }
}

async function loadTokens() {
  tokens.value = await request('/api-tokens')
}

function createToken() {
  if (busy.value) return
  run(async () => {
    const expiresAt = new Date(expiry.value)
    if (!Number.isFinite(expiresAt.getTime()) || expiresAt <= new Date()) {
      error.value = 'tokenExpiryInvalid'
      return
    }

    const created = await request('/api-tokens', {
      method: 'POST',
      body: JSON.stringify({ name: name.value.trim(), expires_at: expiresAt.toISOString() }),
    })
    name.value = ''
    expiry.value = ''
    newToken.value = created.token
    await loadTokens()
  })
}

function revokeToken(token) {
  if (busy.value || !window.confirm(t('confirmRevokeToken', { name: token.name }))) return
  run(async () => {
    await request(`/api-tokens/${token.id}/revoke`, { method: 'POST' })
    await loadTokens()
  })
}

onMounted(() => run(loadTokens))
</script>

<template>
  <main class="token-page">
    <p>
      <RouterLink to="/app">{{ t('backWorkspace') }}</RouterLink>
    </p>
    <h1>{{ t('apiTokens') }}</h1>

    <form
      @submit.prevent="createToken"
      @input.capture="clearValidationMessage"
      @invalid.capture="localizeValidationMessage"
    >
      <label>{{ t('tokenName') }}<input v-model="name" maxlength="100" required /></label>
      <label>{{ t('tokenExpiry') }}<input v-model="expiry" type="datetime-local" required /></label>
      <button class="button" type="submit" :disabled="busy">{{ t('createToken') }}</button>
    </form>

    <div v-if="newToken" class="token-secret">
      <p>{{ t('copyTokenNow') }}</p>
      <code>{{ newToken }}</code>
      <button class="button outline" type="button" @click="newToken = ''">
        {{ t('hideToken') }}
      </button>
    </div>
    <p v-if="busy" role="status">{{ t('loading') }}</p>
    <p v-if="error" role="alert">{{ t(error) }}</p>
    <p v-if="!busy && !error && !tokens.length">{{ t('noTokens') }}</p>
    <div v-if="tokens.length" class="table-wrapper">
      <table>
        <thead>
          <tr>
            <th scope="col">{{ t('tokenName') }}</th>
            <th scope="col">{{ t('tokenCreator') }}</th>
            <th scope="col">{{ t('tokenCreated') }}</th>
            <th scope="col">{{ t('tokenExpiry') }}</th>
            <th scope="col">{{ t('tokenLastUsed') }}</th>
            <th scope="col">{{ t('tokenStatus') }}</th>
            <th scope="col">{{ t('tokenActions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="token in tokens" :key="token.id">
            <td>{{ token.name }}</td>
            <td>{{ token.created_by_user_id }}</td>
            <td>{{ formatDate(token.created_at) }}</td>
            <td>{{ formatDate(token.expires_at) }}</td>
            <td>
              {{ token.last_used_at === 'Never' ? t('never') : formatDate(token.last_used_at) }}
            </td>
            <td>{{ t(statusLabels[token.status]) }}</td>
            <td>
              <button
                v-if="token.status === 'active'"
                class="button outline"
                type="button"
                :disabled="busy"
                @click="revokeToken(token)"
              >
                {{ t('revokeToken') }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </main>
</template>

<style scoped>
.token-page {
  padding: 36px clamp(16px, 5vw, 72px);
}
form {
  display: flex;
  align-items: end;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 24px;
}
label {
  display: grid;
  gap: 4px;
}
input {
  padding: 10px;
  font: inherit;
}
.token-secret {
  margin-block: 16px;
  overflow-wrap: anywhere;
}
.token-secret button {
  margin-inline-start: 12px;
}
.table-wrapper {
  overflow-x: auto;
}
table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
}
th,
td {
  padding: 8px 12px;
  border-bottom: 1px solid #c6d9ee;
}
</style>
