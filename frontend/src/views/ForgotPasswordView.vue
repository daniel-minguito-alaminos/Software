<script setup>
import { ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { createPasswordClient } from '../auth/password-client'

const router = useRouter()
const email = ref('')
const submitting = ref(false)
const requested = ref(false)
const errorMessage = ref('')
const unavailable = 'Password reset is temporarily unavailable. Please try again later.'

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
        ? 'Please wait a moment before requesting another reset link.'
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
      <h1 id="recovery-title">Reset your password</h1>
      <p v-if="requested" role="status">
        If an account exists for that email address, you’ll receive a password reset link.
      </p>
      <form v-else @submit.prevent="requestReset">
        <label>
          Work email
          <input v-model="email" name="email" type="email" autocomplete="email" required />
        </label>
        <button class="button" type="submit" :disabled="submitting">
          {{ submitting ? 'Sending…' : 'Send reset link' }}
        </button>
        <p v-if="errorMessage" role="alert">{{ errorMessage }}</p>
      </form>
      <RouterLink to="/login">Back to login</RouterLink>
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
