<script setup>
import { onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { createPasswordClient } from '../auth/password-client'
import { signOut } from '../auth/session'
import { clearValidationMessage, localizeValidationMessage, t } from '../i18n'

const props = defineProps({ recovery: Boolean })
const route = useRoute()
const router = useRouter()
const callbackPath = route.path
const state = ref('loading')
const email = ref('')
const password = ref('')
const confirmation = ref('')
const message = ref('')
const submitting = ref(false)

let client
let linkAttempt = 0

async function openPasswordLink(hash) {
  const attempt = ++linkAttempt
  state.value = 'loading'
  password.value = ''
  confirmation.value = ''
  message.value = ''

  const params = new URLSearchParams(hash.slice(1))
  const accessToken = params.get('access_token')
  const refreshToken = params.get('refresh_token')
  const expectedType = props.recovery ? 'recovery' : 'invite'

  if (hash) await router.replace({ path: callbackPath })
  if (attempt !== linkAttempt) return

  if (params.get('type') !== expectedType || !accessToken || !refreshToken) {
    state.value = 'invalid'
    return
  }

  let linkClient
  try {
    linkClient = createPasswordClient()
  } catch {
    state.value = 'configuration-error'
    return
  }
  if (!linkClient) {
    state.value = 'configuration-error'
    return
  }

  try {
    const { data, error } = await linkClient.auth.setSession({
      access_token: accessToken,
      refresh_token: refreshToken,
    })
    if (attempt !== linkAttempt) return

    if (error || !data.user?.email_confirmed_at) {
      state.value = 'invalid'
      return
    }

    client = linkClient
    email.value = data.user.email
    state.value = 'password'
  } catch {
    if (attempt === linkAttempt) state.value = 'invalid'
  }
}

onMounted(() => openPasswordLink(route.hash))
watch(() => route.hash, (hash) => {
  if (hash && route.path === callbackPath) openPasswordLink(hash)
})

async function savePassword() {
  if (submitting.value || state.value !== 'password') return

  message.value = ''
  if (password.value !== confirmation.value) {
    message.value = 'passwordsDoNotMatch'
    return
  }

  const attempt = linkAttempt
  const passwordClient = client
  submitting.value = true
  try {
    const { error } = await passwordClient.auth.updateUser({ password: password.value })
    if (attempt !== linkAttempt) {
      if (!error) await passwordClient.auth.signOut({ scope: 'local' })
      return
    }
    if (error) {
      if (props.recovery && (error.status === 401 || error.code === 'session_not_found')) {
        password.value = ''
        confirmation.value = ''
        state.value = 'invalid'
        return
      }
      if (props.recovery && error.code === 'same_password') {
        message.value = 'differentPassword'
        return
      }
      message.value = 'passwordSetupFailed'
      return
    }
    password.value = ''
    confirmation.value = ''
    state.value = 'done'
    if (props.recovery) await signOut()
    await passwordClient.auth.signOut({ scope: 'local' })
  } catch {
    if (attempt === linkAttempt && state.value !== 'done') {
      message.value = 'passwordRetryFailed'
    }
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <main class="setup">
    <section aria-labelledby="setup-title">
      <h1 id="setup-title">{{ t(recovery ? 'setNewPassword' : 'setPassword') }}</h1>
      <p v-if="state === 'loading'" role="status">
        {{ t(recovery ? 'openingResetLink' : 'openingInvitation') }}
      </p>
      <p v-else-if="state === 'invalid'" role="alert">
        {{ t(recovery ? 'invalidResetLink' : 'invalidInvitation') }}
      </p>
      <p v-else-if="state === 'configuration-error'" role="alert">
        {{ t(recovery ? 'resetConfigUnavailable' : 'verificationUnavailable') }}
      </p>
      <form v-else-if="state === 'password'" @input.capture="clearValidationMessage" @invalid.capture="localizeValidationMessage" @submit.prevent="savePassword">
        <p role="status">
          {{ t(recovery ? 'newPasswordForEmail' : 'emailVerified', { email }) }}
        </p>
        <label>
          {{ t('newPassword') }}
          <input v-model="password" type="password" autocomplete="new-password" minlength="12" required />
        </label>
        <label>
          {{ t('repeatPassword') }}
          <input v-model="confirmation" type="password" autocomplete="new-password" minlength="12" required />
        </label>
        <button class="button" type="submit" :disabled="submitting">
          {{ t(submitting ? 'saving' : 'savePassword') }}
        </button>
      </form>
      <p v-else-if="state === 'done'" role="status">
        {{ t(recovery ? 'passwordResetDone' : 'passwordSaved') }}
      </p>
      <p v-if="message" role="alert">{{ t(message) }}</p>
      <RouterLink v-if="recovery && state === 'invalid'" to="/forgot-password">
        {{ t('requestNewResetLink') }}
      </RouterLink>
      <RouterLink v-if="recovery && !submitting" to="/login">
        {{ t('backLogin') }}
      </RouterLink>
      <RouterLink v-else-if="!recovery" to="/">{{ t('backHome') }}</RouterLink>
    </section>
  </main>
</template>

<style scoped>
.setup { max-width: 520px; margin: 42px auto; padding: 0 16px; }
section { display: grid; gap: 16px; padding: 28px; background: white; border: 1px solid #c6d9ee; border-radius: 16px; }
form, label { display: grid; gap: 8px; }
form { gap: 16px; }
input { padding: 10px 12px; border: 1px solid #93abc9; border-radius: 7px; font: inherit; }
</style>
