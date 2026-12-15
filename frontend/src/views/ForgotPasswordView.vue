<script setup>
import { ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { createPasswordClient } from '../auth/password-client'
import { clearValidationMessage, localizeValidationMessage, t } from '../i18n'

const router = useRouter()
const email = ref('')
const submitting = ref(false)
const requested = ref(false)
const errorMessage = ref('')
const unavailable = 'resetUnavailable'

async function requestReset() {
  if (submitting.value) return

  submitting.value = true
  errorMessage.value = ''
  try {
    const client = createPasswordClient()
    if (!client) {
      errorMessage.value = unavailable
      return
    }

    const path = router.resolve({ name: 'reset-password' }).href
    const { error } = await client.auth.resetPasswordForEmail(email.value.trim().toLowerCase(), {
      redirectTo: new URL(path, window.location.origin).href,
    })

    if (error && error.code !== 'user_not_found') {
      errorMessage.value = error.status === 429
        ? 'resetRateLimit'
        : unavailable
      return
    }

    requested.value = true
  } catch {
    errorMessage.value = unavailable
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <main class="recovery">
    <section aria-labelledby="recovery-title">
      <h1 id="recovery-title">{{ t('resetPassword') }}</h1>
      <p v-if="requested" role="status">
        {{ t('resetAcknowledgement') }}
      </p>
      <form v-else @input.capture="clearValidationMessage" @invalid.capture="localizeValidationMessage" @submit.prevent="requestReset">
        <label>
          {{ t('workEmail') }}
          <input v-model="email" name="email" type="email" autocomplete="email" required />
        </label>
        <button class="button" type="submit" :disabled="submitting">
          {{ t(submitting ? 'sending' : 'sendResetLink') }}
        </button>
        <p v-if="errorMessage" role="alert">{{ t(errorMessage) }}</p>
      </form>
      <RouterLink to="/login">{{ t('backLogin') }}</RouterLink>
    </section>
  </main>
</template>

<style scoped>
.recovery { max-width: 520px; margin: 42px auto; padding: 0 16px; }
section { display: grid; gap: 16px; padding: 28px; background: white; border: 1px solid #c6d9ee; border-radius: 16px; }
form, label { display: grid; gap: 8px; }
form { gap: 16px; }
input { padding: 10px 12px; border: 1px solid #93abc9; border-radius: 7px; font: inherit; }
</style>
