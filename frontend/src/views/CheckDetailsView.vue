<script setup>
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import FirmenbuchCompany from '../FirmenbuchCompany.vue'
import GisaLicences from '../GisaLicences.vue'
import SourceTimestamps, { formatDateTime } from '../SourceTimestamps.vue'
import { request } from '../api/auth'
import { sourceFindingLabel } from '../source-findings'

const route = useRoute()
const check = ref(null)
const loading = ref(true)
const error = ref('')
const hfuDetails = computed(
  () => check.value?.sources.find((source) => source.hfu_details)?.hfu_details,
)

function sourceStatus(source) {
  if (source.status === 'checked') {
    if (source.finding) return sourceFindingLabel(source.finding, source.name)
    return source.valid ? 'Valid VAT number' : 'Invalid VAT number'
  }
  if (source.status === 'unavailable') return source.error?.message ?? 'Unavailable'
  if (source.status === 'missing_input') {
    if (source.name === 'GISA' || source.name === 'Firmenbuch') {
      return 'Firmenbuch number not provided.'
    }
    return 'VAT number not provided.'
  }
  return 'Not yet implemented'
}

onMounted(async () => {
  try {
    check.value = await request(`/partner-checks/${route.params.id}`)
  } catch (err) {
    error.value = err.message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <main class="details-page">
    <h1>Check details</h1>
    <p><RouterLink to="/app/checks">Back to check history</RouterLink></p>

    <p v-if="loading" role="status">Loading check…</p>
    <p v-else-if="error" role="alert">{{ error }}</p>

    <section v-else-if="check">
      <h2>{{ check.identifier }}</h2>
      <p v-if="hfuDetails?.company_name">Company name (HFU) · {{ hfuDetails.company_name }}</p>
      <p v-if="hfuDetails?.company_address">Address (HFU) · {{ hfuDetails.company_address }}</p>
      <p>
        Checked on
        <time :datetime="check.checked_at">{{ formatDateTime(check.checked_at) ?? 'Not available' }}</time>
      </p>
      <dl>
        <div v-for="source in check.sources" :key="source.name">
          <dt>{{ source.name }}</dt>
          <dd>{{ sourceStatus(source) }}</dd>
          <dd v-if="source.firmenbuch_details?.company">
            <FirmenbuchCompany :company="source.firmenbuch_details.company" />
          </dd>
          <dd v-if="source.gisa_licences?.length">
            <GisaLicences :licences="source.gisa_licences" />
          </dd>
          <SourceTimestamps :source="source" />
          <template v-if="source.hfu_details">
            <dd>
              HFU reference date ·
              <time :datetime="source.hfu_details.reference_date">{{ source.hfu_details.reference_date }}</time>
            </dd>
            <dd>Employer category · {{ source.hfu_details.employer_listed ? 'Listed' : 'Not listed' }}</dd>
            <dd>One-person business category · {{ source.hfu_details.sole_proprietor_listed ? 'Listed' : 'Not listed' }}</dd>
          </template>
        </div>
      </dl>
    </section>
  </main>
</template>

<style scoped>
.details-page {
  padding: 44px clamp(16px, 5vw, 72px);
}

dl > div {
  margin-block: 12px;
}

dt {
  font-weight: 650;
}

dd {
  margin-inline-start: 0;
}
</style>
