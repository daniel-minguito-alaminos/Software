<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import FirmenbuchCompany from './FirmenbuchCompany.vue'
import GisaLicences from './GisaLicences.vue'
import { request } from './api/auth'
import { sourceDescription, sourceNameLabel } from './source-findings'
import { formatDate, t } from './i18n'

const router = useRouter()
const vatNumber = ref('')
const firmenbuchNumber = ref('')
const action = ref('')
const recentMatch = ref(null)
const checking = computed(() => Boolean(action.value))
const error = ref('')
const result = ref(null)
const hfuDetails = computed(
  () => result.value?.sources.find((source) => source.hfu_details)?.hfu_details,
)

function clearMessages() {
  error.value = ''
  result.value = null
  recentMatch.value = null
}

async function checkPartner() {
  if (checking.value || recentMatch.value) return
  clearMessages()

  const identifier = vatNumber.value.replace(/\s/g, '').toUpperCase()
  const firmenbuch = firmenbuchNumber.value.trim().toLowerCase()
  if (!identifier && !firmenbuch) {
    error.value = 'enterIdentifier'
    return
  }
  if (identifier && !/^ATU[0-9]{8}$/.test(identifier)) {
    error.value = 'invalidVAT'
    return
  }
  if (firmenbuch && !/^[0-9]{1,6}[a-z]$/.test(firmenbuch)) {
    error.value = 'invalidFirmenbuch'
    return
  }

  const inputs = {
    identifier: identifier || null,
    firmenbuch_number: firmenbuch || null,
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
        aria-describedby="partner-check-inputs"
        :disabled="checking"
        @input="clearMessages"
      />
      <label for="firmenbuch-number">{{ t('firmenbuchNumber') }}</label>
      <input
        id="firmenbuch-number"
        v-model="firmenbuchNumber"
        type="text"
        placeholder="34160k"
        autocomplete="off"
        aria-describedby="partner-check-inputs"
        :disabled="checking"
        @input="clearMessages"
      />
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

    <div v-if="result" class="results" role="status">
      <h3>{{ t('resultsFor', { identifier: result.identifier }) }}</h3>
      <p v-if="hfuDetails?.company_name">{{ t('companyNameHFU') }} · {{ hfuDetails.company_name }}</p>
      <p v-if="hfuDetails?.company_address">{{ t('companyAddressHFU') }} · {{ hfuDetails.company_address }}</p>
      <dl>
        <div v-for="source in result.sources" :key="source.name" class="source">
          <dt>{{ sourceNameLabel(source.name) }}</dt>
          <dd>{{ sourceDescription(source) }}</dd>
          <dd v-if="source.firmenbuch_details?.company">
            <FirmenbuchCompany :company="source.firmenbuch_details.company" />
          </dd>
          <dd v-if="source.gisa_licences?.length">
            <GisaLicences :licences="source.gisa_licences" />
          </dd>
          <dd v-if="(source.name === 'HFU List' || source.name === 'Firmenbuch') && source.checked_at">
            {{ t('checkedOn', { date: formatDate(source.checked_at) }) }}
          </dd>
        </div>
      </dl>
    </div>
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

form, dl {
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

.results, .vat-check p {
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

.source {
  padding-top: 10px;
  border-top: 1px solid #c6d9ee;
}

dt {
  font-weight: 600;
}

dd {
  margin: 2px 0 0;
}
</style>
