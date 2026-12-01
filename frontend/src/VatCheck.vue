<script setup>
import { computed, ref } from 'vue'
import FirmenbuchCompany from './FirmenbuchCompany.vue'
import GisaLicences from './GisaLicences.vue'
import { request } from './api/auth'
import { sourceFindingLabel } from './source-findings'

const vatNumber = ref('')
const firmenbuchNumber = ref('')
const checking = ref(false)
const error = ref('')
const result = ref(null)
const hfuDetails = computed(
  () => result.value?.sources.find((source) => source.hfu_details)?.hfu_details,
)

function clearMessages() {
  error.value = ''
  result.value = null
}

function sourceDescription(source) {
  if (source.status === 'checked') {
    if (source.finding) return sourceFindingLabel(source.finding, source.name)
    return source.valid ? 'Checked · Valid VAT number' : 'Checked · VAT number not valid'
  }
  if (source.status === 'unavailable') {
    return source.error?.message ?? 'Unavailable · Try again later'
  }
  if (source.status === 'missing_input') {
    if (source.name === 'GISA' || source.name === 'Firmenbuch') {
      return 'Firmenbuch number not provided.'
    }
    return 'VAT number not provided.'
  }
  return 'Not yet implemented'
}

async function checkPartner() {
  if (checking.value) return
  clearMessages()

  const identifier = vatNumber.value.replace(/\s/g, '').toUpperCase()
  const firmenbuch = firmenbuchNumber.value.trim().toLowerCase()
  if (!identifier && !firmenbuch) {
    error.value = 'Enter a VAT / UID or Firmenbuch number.'
    return
  }
  if (identifier && !/^ATU[0-9]{8}$/.test(identifier)) {
    error.value = 'Enter ATU followed by eight digits, for example ATU12345678.'
    return
  }
  if (firmenbuch && !/^[0-9]{1,6}[a-z]$/.test(firmenbuch)) {
    error.value = 'Enter a valid Firmenbuch number, for example 34160k.'
    return
  }

  checking.value = true
  try {
    result.value = await request('/partner-check', {
      method: 'POST',
      body: JSON.stringify({
        identifier: identifier || undefined,
        firmenbuch_number: firmenbuch || undefined,
      }),
    })
  } catch (err) {
    error.value = err.status === 401
      ? 'Your session has expired. Log in again to run a check.'
      : err.message
  } finally {
    checking.value = false
  }
}
</script>

<template>
  <section class="vat-check" aria-labelledby="partner-check-title">
    <h2 id="partner-check-title">Check a business partner</h2>
    <p id="partner-check-inputs">Enter either number or both.</p>

    <form @submit.prevent="checkPartner">
      <label for="vat-number">Austrian VAT / UID number</label>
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
      <label for="firmenbuch-number">Firmenbuch number</label>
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
      <button class="button" type="submit" :disabled="checking">
        {{ checking ? 'Checking…' : 'Run check' }}
      </button>
    </form>

    <p v-if="checking" role="status">Checking the available sources…</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>

    <div v-if="result" class="results" role="status">
      <h3>Results for {{ result.identifier }}</h3>
      <p v-if="hfuDetails?.company_name">Company name (HFU) · {{ hfuDetails.company_name }}</p>
      <p v-if="hfuDetails?.company_address">Address (HFU) · {{ hfuDetails.company_address }}</p>
      <dl>
        <div v-for="source in result.sources" :key="source.name" class="source">
          <dt>{{ source.name }}</dt>
          <dd>{{ sourceDescription(source) }}</dd>
          <dd v-if="source.firmenbuch_details?.company">
            <FirmenbuchCompany :company="source.firmenbuch_details.company" />
          </dd>
          <dd v-if="source.gisa_licences?.length">
            <GisaLicences :licences="source.gisa_licences" />
          </dd>
          <dd v-if="(source.name === 'HFU List' || source.name === 'Firmenbuch') && source.checked_at">
            Checked on {{ new Date(source.checked_at).toLocaleString() }}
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
