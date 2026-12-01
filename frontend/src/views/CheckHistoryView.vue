<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { request } from '../api/auth'
import { sourceFindingLabel } from '../source-findings'

const checks = ref([])
const loading = ref(true)
const error = ref('')

function checkStatus(sources) {
  const vies = sources.find((source) => source.name === 'VIES')
  if (sources.some((source) => source.error?.code === 'firmenbuch_demo')) {
    return 'Firmenbuch demo - simulated data'
  }
  if (vies?.status === 'checked') {
    return vies.valid ? 'Valid VAT number' : 'Invalid VAT number'
  }
  if (vies?.status === 'missing_input') {
    const firmenbuch = sources.find((source) => source.name === 'Firmenbuch')
    if (firmenbuch?.finding) return sourceFindingLabel(firmenbuch.finding, firmenbuch.name)
    const gisa = sources.find((source) => source.name === 'GISA')
    if (gisa?.finding) return sourceFindingLabel(gisa.finding, gisa.name)
    return 'Registry checks unavailable'
  }
  return vies?.status === 'unavailable' ? 'Unavailable' : 'Not yet implemented'
}

onMounted(async () => {
  try {
    checks.value = await request('/partner-checks')
  } catch (err) {
    error.value = err.message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <main class="history-page">
    <h1>Check history</h1>
    <p><RouterLink to="/app">Back to workspace</RouterLink></p>

    <p v-if="loading" role="status">Loading checks…</p>
    <p v-else-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!checks.length">No partner checks have been saved yet.</p>

    <ul v-else>
      <li v-for="check in checks" :key="check.id">
        <RouterLink :to="{ name: 'check-details', params: { id: check.id } }">
          {{ check.identifier }}
        </RouterLink>
        · {{ new Date(check.checked_at).toLocaleString() }}
        · {{ checkStatus(check.sources) }}
      </li>
    </ul>
  </main>
</template>

<style scoped>
.history-page {
  padding: 44px clamp(16px, 5vw, 72px);
}

li {
  margin-block: 12px;
}
</style>
