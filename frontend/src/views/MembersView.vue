<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { request } from '../api/auth'
import { clearValidationMessage, localizeValidationMessage, t } from '../i18n'

const props = defineProps({ system: Boolean })
const members = ref([])
const email = ref('')
const role = ref('request_user')
const error = ref('')
const notice = ref('')
const busy = ref(true)

const roleLabels = {
  super_admin: 'superAdminRole',
  org_admin: 'orgAdminRole',
  request_user: 'requestUserRole',
  review_user: 'reviewUserRole',
}

async function run(action) {
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await action()
  } catch (err) {
    error.value = err.messageKey ?? 'genericError'
  } finally {
    busy.value = false
  }
}

async function loadMembers() {
  members.value = await request(props.system ? '/system/users' : '/organization/users')
}

function addMember() {
  if (busy.value) return
  run(async () => {
    const member = await request('/organization/users', {
      method: 'POST',
      body: JSON.stringify({ email: email.value.trim(), role: role.value }),
    })
    email.value = ''
    notice.value = member.is_verified ? 'memberReactivated' : 'memberInvited'
    await loadMembers()
  })
}

function removeMember(member) {
  if (busy.value || !window.confirm(t('confirmRemoveMember', { email: member.email }))) return
  run(async () => {
    await request(`/organization/users/${member.id}`, { method: 'DELETE' })
    members.value = members.value.filter(({ id }) => id !== member.id)
    notice.value = 'memberRemoved'
  })
}

onMounted(() => run(loadMembers))
</script>

<template>
  <main class="member-page">
    <p>
      <RouterLink to="/app">{{ t('backWorkspace') }}</RouterLink>
    </p>
    <h1>{{ t(system ? 'systemUsers' : 'organizationUsers') }}</h1>

    <form
      v-if="!system"
      @submit.prevent="addMember"
      @input.capture="clearValidationMessage"
      @invalid.capture="localizeValidationMessage"
    >
      <label>
        {{ t('workEmail') }}
        <input v-model="email" type="email" maxlength="320" required />
      </label>
      <label>
        {{ t('role') }}
        <select v-model="role">
          <option value="request_user">{{ t('requestUserRole') }}</option>
          <option value="review_user">{{ t('reviewUserRole') }}</option>
        </select>
      </label>
      <button class="button" type="submit" :disabled="busy">{{ t('addMember') }}</button>
    </form>

    <p v-if="busy" role="status">{{ t('loading') }}</p>
    <p v-if="notice" role="status">{{ t(notice) }}</p>
    <p v-if="error" role="alert">{{ t(error) }}</p>
    <p v-if="!busy && !error && !members.length">{{ t('noUsers') }}</p>
    <ul v-if="members.length">
      <li v-for="member in members" :key="member.id">
        <strong>{{ member.email }}</strong>
        · {{ t(roleLabels[member.role] ?? 'unknownRole') }} ·
        {{
          t(
            member.is_active
              ? member.is_verified
                ? 'memberActive'
                : 'memberPending'
              : 'memberInactive',
          )
        }}
        <span v-if="system && member.organization_id">
          · {{ t('organizationId', { id: member.organization_id }) }}</span
        >
        <button
          v-if="!system && ['request_user', 'review_user'].includes(member.role)"
          class="button outline"
          type="button"
          :disabled="busy"
          @click="removeMember(member)"
        >
          {{ t('removeMember') }}
        </button>
      </li>
    </ul>
  </main>
</template>

<style scoped>
.member-page {
  padding: 36px clamp(16px, 5vw, 72px);
}
form {
  display: flex;
  align-items: end;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 24px;
}
label {
  display: grid;
  gap: 4px;
}
input,
select {
  padding: 10px;
  font: inherit;
}
ul {
  padding-inline-start: 20px;
}
li {
  margin-block: 10px;
  overflow-wrap: anywhere;
}
li button {
  margin-inline-start: 8px;
}
</style>
