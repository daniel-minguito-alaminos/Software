// Calls to the backend API.
// The session lives in an HttpOnly cookie set by the backend; JavaScript
// never reads or stores the token.

import { t } from '../i18n'

const API_BASE = '/api'

const detailKeys = new Map([
  ['Incorrect email or password.', 'wrongCredentials'],
  ['Please verify your email address before logging in.', 'emailNotVerified'],
  ['Please verify your email.', 'emailNotVerified'],
  ['An account or organization already exists with these details.', 'duplicateOrganization'],
  ['Your account must be linked to an organization.', 'organizationRequired'],
  ['Enter an Austrian VAT / UID number: ATU followed by eight digits.', 'invalidVAT'],
  ['Enter an Austrian VAT / UID or Firmenbuch number.', 'enterIdentifier'],
  ['Enter a valid Firmenbuch number, for example 34160k.', 'invalidFirmenbuch'],
  ['Start date cannot be after end date.', 'invalidDateRange'],
  ['Partner check not found.', 'checkNotFound'],
  ['This email is already registered.', 'memberAlreadyRegistered'],
  ['User not found in your organization.', 'memberNotFound'],
  ['Expiry date must be in the future.', 'tokenExpiryInvalid'],
  ['Active token not found.', 'notFound'],
  ['The invitation could not be sent.', 'invitationUnavailable'],
])

const statusKeys = {
  401: 'unauthorized',
  403: 'forbidden',
  404: 'notFound',
  422: 'invalidRequest',
  429: 'tooManyAttempts',
}

export class ApiError extends Error {
  constructor(messageKey, status, validationFields = []) {
    super(t(messageKey))
    this.messageKey = messageKey
    this.name = 'ApiError'
    this.status = status
    this.validationFields = validationFields
  }
}

export async function request(path, { responseType, ...options } = {}) {
  let response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      ...options,
    })
  } catch {
    throw new ApiError('serverUnavailable', 0)
  }

  if (!response.ok) {
    let messageKey = response.status >= 500 ? 'serverUnavailable' : statusKeys[response.status] ?? 'genericError'
    let validationFields = []
    try {
      const data = await response.json()
      messageKey = detailKeys.get(data.detail) ?? messageKey
      if (response.status === 422 && Array.isArray(data.detail)) {
        const fields = data.detail.map((issue) => issue?.loc)
        validationFields = fields
          .filter((loc) => Array.isArray(loc) && loc[0] === 'body' && typeof loc[1] === 'string')
          .map((loc) => loc[1])
      }
    } catch {
      // No JSON body (e.g. the dev proxy cannot reach the backend).
    }
    throw new ApiError(messageKey, response.status, validationFields)
  }

  if (response.status === 204) return null
  return responseType === 'blob' ? response.blob() : response.json()
}

export function login(email, password) {
  return request('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  })
}

export function logout() {
  return request('/auth/logout', { method: 'POST' })
}

// Returns the logged-in user, or null when there is no valid session.
export async function getCurrentUser() {
  try {
    return await request('/auth/me')
  } catch (error) {
    if (error.status === 401) return null
    throw error
  }
}

export function registerOrganization({ firstName, lastName, email, organizationNumber }) {
  return request('/auth/register', {
    method: 'POST',
    body: JSON.stringify({
      first_name: firstName,
      last_name: lastName,
      email,
      organization_number: organizationNumber,
    }),
  })
}