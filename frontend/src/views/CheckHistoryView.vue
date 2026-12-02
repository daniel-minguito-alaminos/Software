<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { request } from '../api/auth'
import { sourceFindingLabel } from '../source-findings'

const checks = ref([])
const loading = ref(true)
const error = ref('')

const search = ref('')
const dateFrom = ref('')
const dateTo = ref('')
const overallResult = ref('')
const initiatedByUserId = ref('')
const historyUsers = ref([])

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


async function loadChecks() {
  loading.value = true
  error.value = ''

  const params = new URLSearchParams()

  if (search.value.trim()) {
    params.set('search', search.value.trim())
  }

  if (dateFrom.value) {
    params.set('date_from', dateFrom.value)
  }

  if (dateTo.value) {
    params.set('date_to', dateTo.value)
  }

  if (overallResult.value) {
    params.set('overall_result', overallResult.value)
  }

  if (initiatedByUserId.value) {
    params.set('initiated_by_user_id', initiatedByUserId.value)
  }

  try {
    const query = params.toString()
    const url = query ? `/partner-checks?${query}` : '/partner-checks'

    checks.value = await request(url)
  } catch (err) {
    error.value = err.message
  } finally {
    loading.value = false
  }
}


async function loadHistoryUsers() {
  try {
    historyUsers.value = await request('/partner-checks/users')
  } catch (err) {
    console.error('Could not load history users:', err)
  }
}

function clearFilters() {
  search.value = ''
  dateFrom.value = ''
  dateTo.value = ''
  overallResult.value = ''
  initiatedByUserId.value = ''

  loadChecks()
}
onMounted(async () => {
  await Promise.all([
    loadChecks(),
    loadHistoryUsers(),
  ])
})
</script>

<template>
  <main class="history-page">
    <h1>Check history</h1>
    <p><RouterLink to="/app">Back to workspace</RouterLink></p>
    <section class="history-filters">
  <h2>Search and filter checks</h2>

  <form @submit.prevent="loadChecks">
    <div class="filter-grid">

      <label>
        Company name or identifier
        <input
          v-model="search"
          type="text"
          placeholder="Search company..."
          maxlength="100"
        />
      </label>

      <label>
        From date
        <input
          v-model="dateFrom"
          type="date"
        />
      </label>

      <label>
        To date
        <input
          v-model="dateTo"
          type="date"
        />
      </label>

      <label>
        Overall result
        <select v-model="overallResult">
          <option value="">All results</option>
          <option value="no_findings">No findings</option>
          <option value="review_required">Review required</option>
          <option value="inconclusive">Inconclusive</option>
        </select>
      </label>

      <label>
        Initiating user
        <select v-model="initiatedByUserId">
          <option value="">All users</option>
          <option
            v-for="user in historyUsers"
            :key="user.id"
            :value="String(user.id)"
          >
            {{ user.name }}
          </option>
        </select>
      </label>

    </div>

    <div class="filter-actions">
      <button type="submit" :disabled="loading">
        Apply filters
      </button>

      <button type="button" class="clear-button" @click="clearFilters">
        Clear filters
      </button>
    </div>
  </form>
</section>

    <p v-if="loading" role="status">Loading checks…</p>
    <p v-else-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!checks.length">
  No checks found. Try changing or clearing your filters.
</p>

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

.history-filters {
  margin: 28px 0;
  padding: 24px;
  border: 1px solid #ddd;
  border-radius: 12px;
}

.history-filters h2 {
  margin-top: 0;
}

.filter-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 16px;
}

.filter-grid label {
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-weight: 500;
}

.filter-grid input,
.filter-grid select {
  padding: 10px;
  border: 1px solid #ccc;
  border-radius: 6px;
  font: inherit;
  width: 100%;
  box-sizing: border-box;
}

.filter-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 20px;
}

.filter-actions button {
  padding: 10px 18px;
  border-radius: 6px;
  border: 1px solid #ccc;
  cursor: pointer;
}

.clear-button {
  background: transparent;
}
</style>
