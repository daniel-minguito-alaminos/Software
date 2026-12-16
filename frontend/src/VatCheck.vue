<script setup>
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import CheckResults from './CheckResults.vue'
import { request } from './api/auth'
import { formatDate, t } from './i18n'

const router = useRouter()
const vatNumber = ref('')
const firmenbuchNumber = ref('')
const action = ref('')
const recentMatch = ref(null)
const checking = computed(() => Boolean(action.value))
const error = ref('')
const result = ref(null)
const fieldErrors = reactive({ identifier: '', firmenbuch_number: '' })
const fieldMessages = { identifier: 'invalidVAT', firmenbuch_number: 'invalidFirmenbuch' }

function clearMessages(field) {
  if (field) fieldErrors[field] = ''
  error.value = ''
  result.value = null
  recentMatch.value = null
}

async function checkPartner() {
  if (checking.value || recentMatch.value) return
  clearMessages()

  const identifier = vatNumber.value.replace(/\s/g, '')
  const firmenbuch = firmenbuchNumber.value.trim()
  fieldErrors.identifier = identifier && !/^ATU[0-9]{8}$/i.test(identifier) ? fieldMessages.identifier : ''
  fieldErrors.firmenbuch_number = firmenbuch && !/^[0-9]{1,6}[a-z]$/i.test(firmenbuch)
    ? fieldMessages.firmenbuch_number
    : ''
  if (!identifier && !firmenbuch) {
    error.value = 'enterIdentifier'
    return
  }
  if (fieldErrors.identifier || fieldErrors.firmenbuch_number) return

  const inputs = {
    identifier: identifier.toUpperCase() || null,
    firmenbuch_number: firmenbuch.toLowerCase() || null,
  }
  action.value = 'lookup'
  try {
    const { match } = await post('/partner-check/recent', inputs)
    if (match) {
      recentMatch.value = { match, inputs }
    } else {
      await runNewCheck(inputs)
    }
  } catch (err) {
    showCheckError(err)
  } finally {
    action.value = ''
  }
}

function post(path, body) {
  return request(path, { method: 'POST', body: JSON.stringify(body) })
}

function showCheckError(err) {
  if (err.status === 422) {
    for (const [field, message] of Object.entries(fieldMessages)) {
      if (err.validationFields?.includes(field) || err.messageKey === message) {
        fieldErrors[field] = message
      }
    }
    if (fieldErrors.identifier || fieldErrors.firmenbuch_number) {
      recentMatch.value = null
      return
    }
  }
  error.value = err.status === 401 ? 'sessionExpired' : err.messageKey ?? 'genericError'
}

async function runNewCheck(inputs) {
  action.value = 'new'
  error.value = ''
  try {
    result.value = await post('/partner-check', inputs)
    recentMatch.value = null
  } catch (err) {
    showCheckError(err)
  } finally {
    action.value = ''
  }
}

function openExisting() {
  if (checking.value || !recentMatch.value) return
  const { inputs, match } = recentMatch.value
  return router.push({
    name: 'recent-check-details',
    state: { recentCheck: { ...inputs, id: match.id, kind: match.kind } },
  })
}
</script>

<template>
  <section class="vat-check" aria-labelledby="partner-check-title">
    <h2 id="partner-check-title">{{ t('checkPartner') }}</h2>
    <p id="partner-check-inputs">{{ t('enterNumbers') }}</p>

    <form @submit.prevent="checkPartner">
      <label for="vat-number">{{ t('vatNumber') }}</label>
      <input
        id="vat-number"
        v-model="vatNumber"
        type="text"
        placeholder="ATU12345678"
        autocomplete="off"
        :aria-describedby="fieldErrors.identifier ? 'partner-check-inputs vat-number-error' : 'partner-check-inputs'"
        :aria-invalid="fieldErrors.identifier ? 'true' : undefined"
        :disabled="checking"
        @input="clearMessages('identifier')"
      />
      <p v-if="fieldErrors.identifier" id="vat-number-error" class="error field-error" role="alert">
        {{ t(fieldErrors.identifier) }}
      </p>
      <label for="firmenbuch-number">{{ t('firmenbuchNumber') }}</label>
      <input
        id="firmenbuch-number"
        v-model="firmenbuchNumber"
        type="text"
        placeholder="34160k"
        autocomplete="off"
        :aria-describedby="fieldErrors.firmenbuch_number ? 'partner-check-inputs firmenbuch-number-error' : 'partner-check-inputs'"
        :aria-invalid="fieldErrors.firmenbuch_number ? 'true' : undefined"
        :disabled="checking"
        @input="clearMessages('firmenbuch_number')"
      />
      <p v-if="fieldErrors.firmenbuch_number" id="firmenbuch-number-error" class="error field-error" role="alert">
        {{ t(fieldErrors.firmenbuch_number) }}
      </p>
      <button class="button" type="submit" :disabled="checking || !!recentMatch">
        {{ t(checking ? 'checking' : 'runCheck') }}
      </button>
    </form>

    <p v-if="checking" role="status">{{ t(action === 'lookup' ? 'checkingSavedResults' : 'checkingSources') }}</p>
    <p v-if="error" class="error" role="alert">{{ t(error) }}</p>

    <section v-if="recentMatch" class="recent-match" aria-labelledby="recent-match-title">
      <h3 id="recent-match-title">{{ t('recentCheckFound') }}</h3>
      <p>{{ t('recentCheckRecordedOn', { date: formatDate(recentMatch.match.checked_at) }) }}</p>
      <div class="actions">
        <button class="button outline" type="button" :disabled="checking" @click="openExisting">
          {{ t('openExistingResult') }}
        </button>
        <button class="button" type="button" :disabled="checking" @click="runNewCheck(recentMatch.inputs)">
          {{ t('runNewCheck') }}
        </button>
      </div>
    </section>

    <CheckResults v-if="result" :check="result" />
  </section>
</template>

<style scoped>
.vat-check {
  max-width: 560px;
  margin: 24px auto;
  padding: 24px;
  background: white;
  border: 1px solid #c6d9ee;
  border-radius: 12px;
}

h2 {
  margin: 0 0 16px;
}

form {
  display: grid;
  gap: 10px;
}

input {
  width: 100%;
  padding: 10px;
  border: 1px solid #a5bcd8;
  border-radius: 7px;
  font: inherit;
}

.vat-check p {
  margin: 16px 0 0;
}

#partner-check-inputs {
  margin: 0 0 12px;
}

.recent-match { margin-top: 16px; padding: 16px; border: 1px solid #c6d9ee; border-radius: 8px; }
.recent-match .actions { margin-top: 12px; }

.error {
  color: #8a1c1c;
}

.vat-check .field-error {
  margin: 0;
}

input[aria-invalid='true'] {
  border-color: #8a1c1c;
}

</style>
