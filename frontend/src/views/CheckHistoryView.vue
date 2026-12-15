<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { request } from '../api/auth'
import { can } from '../auth/session'
import { sourceFindingLabel } from '../source-findings'
import { formatDate, t } from '../i18n'

// Saved checks
const checks = ref([])
const loading = ref(true)
const error = ref('')
const deletionError = ref('')
const selectedChecks = ref([])
const deleting = ref(false)

async function deleteSelectedChecks() {
  if (deleting.value || !selectedChecks.value.length) return

  const ids = selectedChecks.value
  const identifiers = checks.value
    .filter((check) => ids.includes(check.id))
    .map((check) => `${check.identifier} (#${check.id})`)
    .join(', ')
  if (!window.confirm(t('confirmDeleteChecks', { identifiers }))) return

  deleting.value = true
  deletionError.value = ''
  try {
    await request('/partner-checks/delete', {
      method: 'POST',
      body: JSON.stringify({ ids }),
    })
    await loadChecks()
  } catch (err) {
    deletionError.value = err.messageKey ?? 'genericError'
  } finally {
    deleting.value = false
  }
}

// Search and filter values
const search = ref('')
const dateFrom = ref('')
const dateTo = ref('')
const overallResult = ref('')
const initiatedByUserId = ref('')
const historyUsers = ref([])

// Display the saved check status
function checkStatus(sources) {
  const vies = sources.find((source) => source.name === 'VIES')

  if (sources.some((source) => source.error?.code === 'firmenbuch_demo')) {
    return t('firmenbuchDemo')
  }

  if (vies?.status === 'checked') {
    return vies.valid ? t('validVatHistory') : t('invalidVatHistory')
  }

  if (vies?.status === 'missing_input') {
    const firmenbuch = sources.find((source) => source.name === 'Firmenbuch')

    if (firmenbuch?.finding) {
      return sourceFindingLabel(firmenbuch.finding, firmenbuch.name)
    }

    const gisa = sources.find((source) => source.name === 'GISA')

    if (gisa?.finding) {
      return sourceFindingLabel(gisa.finding, gisa.name)
    }

    return t('registryUnavailable')
  }

  return vies?.status === 'unavailable' ? t('unavailable') : t('notImplemented')
}

// Load checks with selected filters
async function loadChecks() {
  loading.value = true
  error.value = ''
  selectedChecks.value = []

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
    error.value = err.messageKey ?? 'genericError'
    checks.value = []
  } finally {
    loading.value = false
  }
}

// Load users from the current organization
async function loadHistoryUsers() {
  try {
    historyUsers.value = await request('/partner-checks/users')
  } catch (err) {
    console.error('Could not load history users:', err)
  }
}

// Clear search and filters
function clearFilters() {
  search.value = ''
  dateFrom.value = ''
  dateTo.value = ''
  overallResult.value = ''
  initiatedByUserId.value = ''

  loadChecks()
}

// Load data when the page opens
onMounted(async () => {
  await Promise.all([loadChecks(), loadHistoryUsers()])
})
</script>

<template>
  <main class="history-page">
    <h1>{{ t('checkHistory') }}</h1>

    <p>
      <RouterLink to="/app">
        {{ t('backWorkspace') }}
      </RouterLink>
    </p>

    <section class="history-filters">
      <h2>{{ t('searchChecks') }}</h2>

      <form @submit.prevent="loadChecks">
        <div class="filter-grid">
          <!-- Search by company name or identifier -->
          <label>
            {{ t('companySearch') }}
            <input
              v-model="search"
              type="text"
              :placeholder="t('searchPlaceholder')"
              maxlength="100"
            />
          </label>

          <!-- Start date -->
          <label>
            {{ t('fromDate') }}
            <input v-model="dateFrom" type="date" />
          </label>

          <!-- End date -->
          <label>
            {{ t('toDate') }}
            <input v-model="dateTo" type="date" />
          </label>

          <!-- Overall result -->
          <label>
            {{ t('overallResult') }}
            <select v-model="overallResult">
              <option value="">
                {{ t('allResults') }}
              </option>
              <option value="no_findings">
                {{ t('noFindings') }}
              </option>
              <option value="review_required">
                {{ t('reviewRequired') }}
              </option>
              <option value="inconclusive">
                {{ t('inconclusive') }}
              </option>
            </select>
          </label>

          <!-- Initiating user -->
          <label>
            {{ t('initiatingUser') }}
            <select v-model="initiatedByUserId">
              <option value="">
                {{ t('allUsers') }}
              </option>
              <option v-for="user in historyUsers" :key="user.id" :value="String(user.id)">
                {{ user.name }}
              </option>
            </select>
          </label>
        </div>

        <div class="filter-actions">
          <button type="submit" :disabled="loading || deleting">
            {{ t('applyFilters') }}
          </button>

          <button type="button" class="clear-button" :disabled="deleting" @click="clearFilters">
            {{ t('clearFilters') }}
          </button>
        </div>
      </form>
    </section>

    <!-- Loading message -->
    <p v-if="loading" role="status">
      {{ t('loadingChecks') }}
    </p>

    <!-- Error message -->
    <p v-else-if="error" role="alert">
      {{ t(error) }}
    </p>

    <!-- Empty results -->
    <p v-else-if="!checks.length">
      {{ t('noChecks') }}
    </p>

    <p v-if="deletionError" role="alert">{{ t(deletionError) }}</p>
    <p v-if="can('delete_checks') && checks.length && !loading">
      <button class="button outline" type="button" :disabled="!selectedChecks.length || deleting" @click="deleteSelectedChecks">
        {{ t('deleteSelectedChecks') }}
      </button>
    </p>

    <!-- Saved checks -->
    <ul v-if="!loading && !error && checks.length">
      <li v-for="check in checks" :key="check.id">
        <input
          v-if="can('delete_checks')"
          v-model="selectedChecks"
          type="checkbox"
          :value="check.id"
          :aria-label="t('selectCheck', { identifier: check.identifier, id: check.id })"
          :disabled="deleting || (selectedChecks.length >= 100 && !selectedChecks.includes(check.id))"
        />
        <RouterLink
          :to="{
            name: 'check-details',
            params: { id: check.id },
          }"
        >
          {{ check.identifier }}
        </RouterLink>

        · {{ formatDate(check.checked_at) }} · {{ checkStatus(check.sources) }}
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
