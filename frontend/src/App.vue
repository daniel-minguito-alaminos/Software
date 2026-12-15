<script setup>
import { ref } from 'vue'
import { RouterLink, RouterView, useRouter } from 'vue-router'
import { currentUser, loadSession, signOut } from './auth/session'
import { t, language, setLanguage } from './i18n'

const router = useRouter()
const signingOut = ref(false)

// Check the login session when the app opens
loadSession()

async function logOut() {
  signingOut.value = true

  try {
    await signOut()
    await router.push('/')
  } finally {
    signingOut.value = false
  }
}
</script>

<template>
  <div class="site">
    <header>
      <!-- Logo -->
      <RouterLink class="brand" to="/">
        <svg viewBox="0 0 32 32" width="30" aria-hidden="true">
          <path fill="currentColor" d="M2 29V15l8-6v20zm10 0V8l8-6v27zm10 0V5l8 6v18z" />
        </svg>
        BizPartnerCheck
      </RouterLink>

      <!-- Navigation for signed-in users -->
      <nav v-if="currentUser" :aria-label="t('accountNavigation')">
        <span class="user" :title="currentUser.email">
          {{ currentUser.email }}
        </span>

        <RouterLink class="button outline" to="/app">
          {{ t('workspace') }}
        </RouterLink>

        <button class="button" type="button" :disabled="signingOut" @click="logOut">
          {{ signingOut ? t('loggingOut') : t('logout') }}
        </button>
      </nav>

      <!-- Navigation for guests -->
      <nav v-else :aria-label="t('accountNavigation')">
        <RouterLink class="button outline" to="/login">
          {{ t('login') }}
        </RouterLink>

        <RouterLink class="button" to="/register">
          {{ t('register') }}
        </RouterLink>
      </nav>

      <!-- Language switcher -->
      <div class="language-switch" role="group" :aria-label="t('languageSelection')">
        <button type="button" :aria-pressed="language.startsWith('en')" @click="setLanguage('en')">
          EN
        </button>

        <button type="button" :aria-pressed="language.startsWith('de')" @click="setLanguage('de')">
          DE
        </button>
      </div>
    </header>

    <!-- Current page -->
    <RouterView :key="$route.path" />
  </div>
</template>

<style>
* { box-sizing: border-box; }
body { margin: 0; background: #f3f8fd; color: #102e5b; font: 16px/1.5 system-ui, sans-serif; }
#app { display: block; max-width: none; padding: 0; margin: 0; }
.site { max-width: 1440px; margin: auto; }
.site header { min-height: 76px; display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; padding: 16px clamp(20px, 5vw, 72px); border-bottom: 1px solid #c6d9ee; }
.site nav, .actions, .brand { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.site a { color: #0847ae; text-decoration: none; }
.site .brand { color: #102e5b; font-weight: 800; font-size: 1.15rem; }
.site .button { display: inline-block; border: 1px solid #0847ae; border-radius: 7px; padding: 10px 17px; background: #0847ae; color: white; font: inherit; font-weight: 650; cursor: pointer; }
.site .button:hover { background: #073680; color: white; }
.site .outline { background: transparent; color: #0847ae; }
.site .button:disabled { opacity: .7; cursor: wait; }
.site .user { max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 600; }
.site :focus-visible { outline: 3px solid #376dc2; outline-offset: 4px; }
.site h1 { color: #102e5b; line-height: 1.04; letter-spacing: -.045em; margin: 0 0 18px; }
.site p { margin: 0 0 24px; }

/* Language switcher */
.language-switch {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px;
  border: 1px solid #c6d9ee;
  border-radius: 8px;
}

.language-switch button {
  padding: 6px 12px;
  border: none;
  border-radius: 5px;
  background: transparent;
  color: #102e5b;
  cursor: pointer;
  font: inherit;
  transition: background-color 0.2s ease;
}

.language-switch button:hover {
  background: #dce9f8;
}

.language-switch button[aria-pressed='true'] {
  background: #0847ae;
  color: white;
  font-weight: 700;
}

.language-switch button[aria-pressed='true']:hover {
  background: #073680;
}
</style>
