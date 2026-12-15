<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import CheckResults from '../CheckResults.vue'
import { request } from '../api/auth'
import { t } from '../i18n'

const props = defineProps({ recent: Boolean })
const route = useRoute()
const check = ref(null)
const loading = ref(true)
const error = ref('')

function formatCombinedCheck(saved) {
  return {
    ...saved,
    identifier: Object.values(saved.inputs).filter(Boolean).join(' · '),
    sources: saved.sources.map((source) => ({
      ...source,
      name: source.source === 'BMF' ? 'BMF Fake Company List' : source.source === 'HFU' ? 'HFU List' : source.source,
      valid: source.source === 'VIES' ? source.finding === 'valid' : undefined,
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

    <CheckResults v-else-if="check" :check="check" />
  </main>
</template>

<style scoped>
.details-page {
  padding: 44px clamp(16px, 5vw, 72px);
}

</style>
