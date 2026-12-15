<script setup>
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import FirmenbuchCompany from '../FirmenbuchCompany.vue'
import GisaLicences from '../GisaLicences.vue'
import { request } from '../api/auth'
import { sourceDescription, sourceNameLabel } from '../source-findings'
import { formatDate, t } from '../i18n'

const props = defineProps({ recent: Boolean })
const route = useRoute()
const overallLabels = { no_findings: 'noFindings', review_required: 'reviewRequired', inconclusive: 'inconclusive' }

const check = ref(null)
const loading = ref(true)
const error = ref('')

// Get saved HFU details
const hfuDetails = computed(
  () => check.value?.sources.find((source) => source.hfu_details)?.hfu_details,
)

function formatCombinedCheck(saved) {
  return {
    ...saved,
    identifier: Object.values(saved.inputs).filter(Boolean).join(' · '),
    sources: saved.sources.map((source) => ({
      ...source,
      name: source.source === 'BMF' ? 'BMF Fake Company List' : source.source === 'HFU' ? 'HFU List' : source.source,
      valid: source.source === 'VIES' ? source.finding === 'valid' : undefined,
      finding: source.source === 'VIES' ? null : source.finding,
      hfu_details: source.source === 'HFU' && source.status === 'checked' ? source.details : null,
      firmenbuch_details: source.source === 'Firmenbuch' ? source.details : null,
      gisa_licences: source.source === 'GISA' ? source.details?.licences : null,
    })),
  }
}

// Load the original saved check
onMounted(async () => {
  try {
    if (!props.recent) {
      check.value = await request(`/partner-checks/${route.params.id}`)
      return
    }
    const selection = window.history.state?.recentCheck
    if (!selection) {
      error.value = 'recentCheckSelectionMissing'
      return
    }
    const saved = await request('/partner-check/recent/details', {
      method: 'POST',
      body: JSON.stringify(selection),
    })
    check.value = saved.inputs ? formatCombinedCheck(saved) : saved
  } catch (err) {
    error.value = err.messageKey ?? 'genericError'
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <main class="details-page">
    <h1>{{ t('checkDetails') }}</h1>

    <p>
      <RouterLink :to="recent ? '/app' : '/app/checks'">
        {{ t(recent ? 'backWorkspace' : 'backCheckHistory') }}
      </RouterLink>
    </p>

    <p v-if="loading" role="status">
      {{ t('loadingCheck') }}
    </p>

    <p v-else-if="error" role="alert">
      {{ t(error) }}
    </p>

    <section v-else-if="check">
      <h2>{{ check.identifier }}</h2>

      <p v-if="hfuDetails?.company_name">
        {{ t('companyNameHFU') }} ·
        {{ hfuDetails.company_name }}
      </p>

      <p v-if="hfuDetails?.company_address">
        {{ t('companyAddressHFU') }} ·
        {{ hfuDetails.company_address }}
      </p>

      <p>
        {{
          t('checkedOn', {
            date: formatDate(check.checked_at),
          })
        }}
      </p>

      <p v-if="check.overall_result">
        {{ t('overallResult') }} · {{ t(overallLabels[check.overall_result]) }}
        · {{ t(check.completion === 'complete' ? 'completeCheck' : 'partialCheck') }}
      </p>

      <dl>
        <div v-for="source in check.sources" :key="source.name">
          <dt>{{ sourceNameLabel(source.name) }}</dt>

          <dd>{{ sourceDescription(source, { saved: true }) }}</dd>
          <dd v-if="check.inputs && source.details">
            <details>
              <summary>{{ t('storedSourceEvidence') }}</summary>
              <pre>{{ JSON.stringify(source.details, null, 2) }}</pre>
            </details>
          </dd>

          <!-- Firmenbuch details -->
          <dd v-if="source.firmenbuch_details?.company">
            <FirmenbuchCompany :company="source.firmenbuch_details.company" />
          </dd>

          <!-- GISA licences -->
          <dd v-if="source.gisa_licences?.length">
            <GisaLicences :licences="source.gisa_licences" />
          </dd>

          <!-- Source check timestamp -->
          <dd
            v-if="(source.name === 'HFU List' || source.name === 'Firmenbuch') && source.checked_at"
          >
            {{
              t('checkedOn', {
                date: formatDate(source.checked_at),
              })
            }}
          </dd>

          <!-- HFU details -->
          <template v-if="source.hfu_details">
            <dd>
              {{ t('hfuReferenceDate') }} ·
              <time :datetime="source.hfu_details.reference_date">
                {{ source.hfu_details.reference_date }}
              </time>
            </dd>

            <dd>
              {{ t('employerCategory') }} ·
              {{ source.hfu_details.employer_listed ? t('listedStatus') : t('notListedStatus') }}
            </dd>

            <dd>
              {{ t('soleProprietorCategory') }} ·
              {{
                source.hfu_details.sole_proprietor_listed ? t('listedStatus') : t('notListedStatus')
              }}
            </dd>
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

pre { white-space: pre-wrap; overflow-wrap: anywhere; }

dd {
  margin-inline-start: 0;
}
</style>
