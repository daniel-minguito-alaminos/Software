import { readonly, ref, watchEffect } from 'vue'

// Get the preferred languages from the browser
const browserLanguages = navigator.languages?.length
  ? navigator.languages
  : [navigator.language || 'en']

// Find the first supported language (English or German)
const preferredLanguage = browserLanguages.find((lang) => {
  const code = lang.toLowerCase().split('-')[0]
  return code === 'en' || code === 'de'
})

// Use German (Germany) or English
const selectedLocale = ref(preferredLanguage?.toLowerCase().startsWith('de') ? 'de-DE' : 'en')
export const language = readonly(selectedLocale)

watchEffect(() => {
  document.documentElement.lang = selectedLocale.value
})

export function formatDate(value) {
  return new Date(value).toLocaleString(language.value === 'de-DE' ? 'de-DE' : 'en-GB')
}

// English and German translations
const translations = {
  en: {
    checkReviewHeading: 'Internal review',
    checkInternalReference: 'Internal reference',
    checkReviewNote: 'Review note',
    saveCheckReview: 'Save review',
    checkReviewSaved: 'Review saved.',
    checkReviewUpdatedAt: 'Last saved: {date}',
    reloadCheckReview: 'Reload review',
    exportCheckReport: 'Export check report (PDF)',
    exportingCheckReport: 'Preparing report…',
    timestampUnavailable: 'Not available',
    checkRecordedAt: 'Check recorded at: {date}',
    lookupCheckedAt: 'Checked at: {date}',
    lookupAttemptedAt: 'Lookup attempted at: {date}',
    referenceDataRetrievedAt: 'Reference data retrieved at: {date}',
    bmfDatasetMissing: 'No validated BMF list has been imported yet.',
    bmfDatasetInvalid: 'The stored BMF list could not be used.',
    bmfDatasetStale: 'List older than 24 hours',
    sourceChecked: "Checked",
    sourceMissingInput: "Missing input",
    incompleteCheck: "Incomplete",
    gisaInputNumber: "GISA licence number",
    companyName: "Company name",
    sourceNeedsAnyInput: "Provide at least one of these identifiers: {fields}.",
    sourceNeedsInput: "Required input: {fields}.",
    lookupProviderError: "The registry could not complete the lookup.",
    lookupAdapterError: "The registry returned a response the application could not process.",
    lookupNotConfigured: "This registry is not configured for this environment.",
    lookupIdentityMismatch: "The registry record could not be linked to this company.",
    checkingSavedResults: "Looking for a recent saved check…",
    recentCheckFound: "Recent check found",
    recentCheckRecordedOn: "This organisation checked the company on {date}.",
    openExistingResult: "Open existing result",
    runNewCheck: "Run new check",
    recentCheckSelectionMissing: "Return to the workspace and select the recent check again.",
    storedSourceEvidence: "Stored source evidence",
    completeCheck: "Complete",
    partialCheck: "Partial",
    storedCheckLabel: "{identifier} · {kind} · #{id} · {date}",
    unknownIdentifier: "Unknown identifier",
    manualCheck: "Manual check",
    combinedCheck: "API check",
    manageSavedChecks: "Manage saved checks",
    checksDeleted: "Saved checks deleted: {count}",
    noSavedChecks: "No saved checks.",
    selectSavedChecks: "Select saved checks",
    confirmPermanentDeletion: "Confirm permanent deletion",
    checksDeletionPermanent: "These checks and their associated evidence will be permanently deleted.",
    deletingChecks: "Deleting…",
    confirmDeletion: "Confirm deletion",
    organizationUsers: "Organization users",
    systemUsers: "System users",
    apiTokens: "API tokens",
    noWorkspacePermissions: "Your account has no workspace permissions. Contact your organization admin.",
    deleteSelectedChecks: "Delete selected checks",
    memberAlreadyRegistered: "This email is already registered.",
    memberNotFound: "User not found in your organization.",
    tokenExpiryInvalid: "Choose an expiry date in the future.",
    superAdminRole: "Super Admin",
    orgAdminRole: "Organization Admin",
    requestUserRole: "Request User",
    reviewUserRole: "Review User",
    unknownRole: "Unknown role",
    memberReactivated: "User access restored.",
    memberInvited: "User invitation created.",
    confirmRemoveMember: "Remove access for {email}?",
    memberRemoved: "User access removed.",
    role: "Role",
    addMember: "Add user",
    removeMember: "Remove access",
    noUsers: "No users found.",
    memberActive: "Active",
    memberPending: "Verification pending",
    memberInactive: "Inactive",
    organizationId: "Organization #{id}",
    tokenExpired: "Expired",
    tokenRevoked: "Revoked",
    confirmRevokeToken: "Revoke the token {name}?",
    tokenName: "Name",
    tokenExpiry: "Expires at",
    createToken: "Create token",
    copyTokenNow: "Copy this token now. It is shown here only once.",
    hideToken: "Hide token",
    noTokens: "No tokens found.",
    tokenCreator: "Creator ID",
    tokenCreated: "Created at",
    tokenLastUsed: "Last used",
    tokenStatus: "Status",
    tokenActions: "Actions",
    never: "Never",
    revokeToken: "Revoke token",
    requiredField: 'Fill out this field.',
    invalidEmail: 'Enter a valid email address, for example name@example.com.',
    minimumLength: 'Enter at least {length} characters.',
    accountNavigation: "Account",
    languageSelection: "Language",
    forgotPassword: "Forgot password?",
    resetPassword: "Reset your password",
    resetUnavailable: "Password reset is temporarily unavailable. Please try again later.",
    resetRateLimit: "Please wait a moment before requesting another reset link.",
    resetAcknowledgement: "If an account exists for that email address, you’ll receive a password reset link.",
    sendResetLink: "Send reset link",
    backLogin: "Back to login",
    setNewPassword: "Set a new password",
    openingResetLink: "Opening your reset link…",
    invalidResetLink: "This reset link is invalid, expired or already used.",
    resetConfigUnavailable: "Password reset is unavailable. Contact the team.",
    newPasswordForEmail: "Set a new password for {email}.",
    passwordResetDone: "Your password has been reset. You can now log in.",
    requestNewResetLink: "Request a new reset link",
    differentPassword: "Choose a password different from your current password.",
    wrongCredentials: "Incorrect email or password.",
    emailNotVerified: "Please verify your email address before logging in.",
    duplicateOrganization: "An account or organization already exists with these details.",
    organizationRequired: "Your account must be linked to an organization.",
    invalidDateRange: "Start date cannot be after end date.",
    checkNotFound: "Partner check not found.",
    tooManyAttempts: "Too many attempts. Try again later.",
    invitationUnavailable: "The invitation could not be sent.",
    invalidRequest: "Check the information you entered and try again.",
    bmfSource: "BMF Fake Company List",
    hfuSource: "HFU List",
    lookupTimedOut: "Unavailable · The source did not respond in time",

    // Saved check details
    backCheckHistory: 'Back to check history',
    loadingCheck: 'Loading check…',
    hfuReferenceDate: 'HFU reference date',
    employerCategory: 'Employer category',
    soleProprietorCategory: 'One-person business category',
    listedStatus: 'Listed',
    notListedStatus: 'Not listed',

    // Check history
    searchPlaceholder: 'Search company...',
    firmenbuchDemo: 'Firmenbuch demo - simulated data',
    registryUnavailable: 'Registry checks unavailable',
    validVatHistory: 'Valid VAT number',
    invalidVatHistory: 'Invalid VAT number',

    // Firmenbuch company details
    legalForm: 'Legal form',
    registeredOffice: 'Registered office',
    address: 'Address',
    registeredActivity: 'Registered activity',
    representatives: 'Representatives in the extract',

    // GISA licence details
    licenceActive: 'Active',
    licenceInactive: 'Inactive',
    licenceUnknown: 'Status unknown',
    responsiblePerson: 'Responsible person',
    additionalDetailsUnavailable: 'Additional details unavailable',

    // BMF results
    bmfConfirmed: 'Confirmed match on the BMF list',
    bmfPossible: 'Possible match on the BMF list · Review required',
    bmfNoMatch: 'No match found on the BMF list',

    // HFU results
    hfuListed: 'Listed on the HFU list',
    hfuNotListed: 'Not listed on the HFU list',

    // GISA results
    gisaActive: 'Active GISA licences found',
    gisaInactive: 'Inactive GISA licence found',
    gisaUnknown: 'GISA licence status unknown',
    gisaNoRecord: 'No GISA licences found',
    gisaAmbiguous: 'GISA could not confirm the licence holder',

    // Firmenbuch results
    firmenbuchFound: 'Company registration found',
    firmenbuchNoRecord: 'No Firmenbuch record found',
    firmenbuchAmbiguous: 'Firmenbuch could not confirm the company · Review required',

    sourceResultUnavailable: 'Source result unavailable',

    // Partner check
    checkPartner: 'Check a business partner',
    enterNumbers: 'Enter either number or both.',
    vatNumber: 'Austrian VAT / UID number',
    firmenbuchNumber: 'Firmenbuch number',
    checking: 'Checking…',
    runCheck: 'Run check',
    checkingSources: 'Checking the available sources…',
    resultsFor: 'Results for {identifier}',
    companyNameHFU: 'Company name (HFU)',
    companyAddressHFU: 'Address (HFU)',
    checkedOn: 'Checked on {date}',

    // Validation messages
    enterIdentifier: 'Enter a VAT / UID or Firmenbuch number.',
    invalidVAT: 'Enter ATU followed by eight digits, for example ATU12345678.',
    invalidFirmenbuch: 'Enter a valid Firmenbuch number, for example 34160k.',
    sessionExpired: 'Your session has expired. Log in again to run a check.',

    // Source results
    validVAT: 'Checked · Valid VAT number',
    invalidVATResult: 'Checked · VAT number not valid',
    sourceUnavailable: 'Unavailable · Try again later',
    missingFirmenbuch: 'Firmenbuch number not provided.',
    missingVAT: 'VAT number not provided.',
    notImplemented: 'Not yet implemented',

    yourWorkspace: 'Your workspace',
    signedInAs: 'Signed in as',

    setPassword: 'Set your password',
    openingInvitation: 'Opening your invitation…',
    invalidInvitation: 'Open the invitation link sent to your email address.',
    verificationUnavailable: 'Email verification is unavailable. Contact the team.',
    emailVerified: 'Email verified for {email}.',
    newPassword: 'New password',
    repeatPassword: 'Repeat password',
    saving: 'Saving…',
    savePassword: 'Save password',
    passwordSaved: 'Your password has been saved.',
    passwordsDoNotMatch: 'The passwords do not match.',
    passwordSetupFailed:
      'Could not set your password. Check the password requirements or ask for a new link.',
    passwordRetryFailed: 'Could not set your password. Please try again.',

    homeTitle: 'Check your business partners',
    homeDescription: 'Company checks for Austria’s construction industry.',

    // Login and registration
    verifyEmail: 'Verify your email before setting a password.',
    firstName: 'First name',
    lastName: 'Last name',
    workEmail: 'Work email',
    organizationNumber: 'Organization number',
    password: 'Password',
    sending: 'Sending…',
    continue: 'Continue',
    loggingIn: 'Logging in…',
    checkInbox: 'Check your inbox for your verification link.',
    alreadyHaveAccount: 'Already have an account?',
    newToBizPartnerCheck: 'New to BizPartnerCheck?',

    workspace: 'Workspace',
    login: 'Log in',
    logout: 'Log out',
    loggingOut: 'Logging out…',
    register: 'Create an account',
    backHome: 'Back to home',
    backWorkspace: 'Back to workspace',

    checkHistory: 'Check history',
    checkDetails: 'Check details',
    searchChecks: 'Search and filter checks',
    companySearch: 'Company name or identifier',
    fromDate: 'From date',
    toDate: 'To date',
    overallResult: 'Overall result',
    initiatingUser: 'Initiating user',
    allResults: 'All results',
    allUsers: 'All users',

    noFindings: 'No findings',
    reviewRequired: 'Review required',
    inconclusive: 'Inconclusive',

    applyFilters: 'Apply filters',
    clearFilters: 'Clear filters',
    loadingChecks: 'Loading checks…',
    noChecks: 'No checks found. Try changing or clearing your filters.',

    // General messages
    loading: 'Loading…',
    unavailable: 'Unavailable',
    error: 'Something went wrong. Please try again.',
    save: 'Save',
    cancel: 'Cancel',
    confirm: 'Confirm',

    // API errors
    serverUnavailable: 'The server is not available right now. Please try again later.',
    genericError: 'Something went wrong. Please try again.',
    unauthorized: 'Your session has expired. Please log in again.',
    forbidden: 'You do not have permission to perform this action.',
    notFound: 'The requested information was not found.',
  },

  de: {
    checkReviewHeading: 'Interne Überprüfung',
    checkInternalReference: 'Interne Referenz',
    checkReviewNote: 'Prüfnotiz',
    saveCheckReview: 'Überprüfung speichern',
    checkReviewSaved: 'Überprüfung gespeichert.',
    checkReviewUpdatedAt: 'Zuletzt gespeichert: {date}',
    reloadCheckReview: 'Überprüfung neu laden',
    exportCheckReport: 'Prüfbericht exportieren (PDF)',
    exportingCheckReport: 'Prüfbericht wird erstellt…',
    timestampUnavailable: 'Nicht verfügbar',
    checkRecordedAt: 'Prüfung gespeichert am: {date}',
    lookupCheckedAt: 'Geprüft am: {date}',
    lookupAttemptedAt: 'Abfrage versucht am: {date}',
    referenceDataRetrievedAt: 'Referenzdaten abgerufen am: {date}',
    bmfDatasetMissing: 'Es wurde noch keine validierte BMF-Liste importiert.',
    bmfDatasetInvalid: 'Die gespeicherte BMF-Liste konnte nicht verwendet werden.',
    bmfDatasetStale: 'Liste älter als 24 Stunden',
    sourceChecked: "Geprüft",
    sourceMissingInput: "Eingabe fehlt",
    incompleteCheck: "Unvollständig",
    gisaInputNumber: "GISA-Gewerbeberechtigungsnummer",
    companyName: "Firmenname",
    sourceNeedsAnyInput: "Geben Sie mindestens eine dieser Kennungen an: {fields}.",
    sourceNeedsInput: "Erforderliche Eingabe: {fields}.",
    lookupProviderError: "Das Register konnte die Abfrage nicht abschließen.",
    lookupAdapterError: "Die Anwendung konnte die Antwort des Registers nicht verarbeiten.",
    lookupNotConfigured: "Dieses Register ist für diese Umgebung nicht konfiguriert.",
    lookupIdentityMismatch: "Der Registereintrag konnte diesem Unternehmen nicht eindeutig zugeordnet werden.",
    checkingSavedResults: "Eine kürzlich gespeicherte Prüfung wird gesucht…",
    recentCheckFound: "Kürzlich durchgeführte Prüfung gefunden",
    recentCheckRecordedOn: "Diese Organisation hat das Unternehmen am {date} geprüft.",
    openExistingResult: "Vorhandenes Ergebnis öffnen",
    runNewCheck: "Neue Prüfung starten",
    recentCheckSelectionMissing: "Kehren Sie zum Arbeitsbereich zurück und wählen Sie die kürzlich durchgeführte Prüfung erneut aus.",
    storedSourceEvidence: "Gespeicherte Quellennachweise",
    completeCheck: "Vollständig",
    partialCheck: "Teilweise abgeschlossen",
    storedCheckLabel: "{identifier} · {kind} · #{id} · {date}",
    unknownIdentifier: "Unbekannte Kennnummer",
    manualCheck: "Manuelle Prüfung",
    combinedCheck: "API-Prüfung",
    manageSavedChecks: "Gespeicherte Prüfungen verwalten",
    checksDeleted: "Gelöschte Prüfungen: {count}",
    noSavedChecks: "Keine gespeicherten Prüfungen.",
    selectSavedChecks: "Gespeicherte Prüfungen auswählen",
    confirmPermanentDeletion: "Dauerhaftes Löschen bestätigen",
    checksDeletionPermanent: "Diese Prüfungen und die zugehörigen Nachweise werden dauerhaft gelöscht.",
    deletingChecks: "Wird gelöscht…",
    confirmDeletion: "Löschen bestätigen",
    organizationUsers: "Benutzer der Organisation",
    systemUsers: "Systembenutzer",
    apiTokens: "API-Token",
    noWorkspacePermissions: "Ihr Konto hat keine Berechtigungen für den Arbeitsbereich. Wenden Sie sich an die Administration Ihrer Organisation.",
    deleteSelectedChecks: "Ausgewählte Prüfungen löschen",
    memberAlreadyRegistered: "Diese E-Mail-Adresse ist bereits registriert.",
    memberNotFound: "Der Benutzer wurde in Ihrer Organisation nicht gefunden.",
    tokenExpiryInvalid: "Wählen Sie ein Ablaufdatum in der Zukunft.",
    superAdminRole: "Systemadministrator",
    orgAdminRole: "Organisationsadministrator",
    requestUserRole: "Anfragender Benutzer",
    reviewUserRole: "Prüfender Benutzer",
    unknownRole: "Unbekannte Rolle",
    memberReactivated: "Der Benutzerzugriff wurde wiederhergestellt.",
    memberInvited: "Die Benutzereinladung wurde erstellt.",
    confirmRemoveMember: "Den Zugriff für {email} entfernen?",
    memberRemoved: "Der Benutzerzugriff wurde entfernt.",
    role: "Rolle",
    addMember: "Benutzer hinzufügen",
    removeMember: "Zugriff entfernen",
    noUsers: "Keine Benutzer gefunden.",
    memberActive: "Aktiv",
    memberPending: "Bestätigung ausstehend",
    memberInactive: "Inaktiv",
    organizationId: "Organisation #{id}",
    tokenExpired: "Abgelaufen",
    tokenRevoked: "Widerrufen",
    confirmRevokeToken: "Das Token {name} widerrufen?",
    tokenName: "Name",
    tokenExpiry: "Läuft ab am",
    createToken: "Token erstellen",
    copyTokenNow: "Kopieren Sie dieses Token jetzt. Es wird nur einmal angezeigt.",
    hideToken: "Token ausblenden",
    noTokens: "Keine Token gefunden.",
    tokenCreator: "Ersteller-ID",
    tokenCreated: "Erstellt am",
    tokenLastUsed: "Zuletzt verwendet",
    tokenStatus: "Status",
    tokenActions: "Aktionen",
    never: "Nie",
    revokeToken: "Token widerrufen",
    requiredField: 'Füllen Sie dieses Feld aus.',
    invalidEmail: 'Geben Sie eine gültige E-Mail-Adresse ein, zum Beispiel name@example.com.',
    minimumLength: 'Geben Sie mindestens {length} Zeichen ein.',
    accountNavigation: "Konto",
    languageSelection: "Sprache",
    forgotPassword: "Passwort vergessen?",
    resetPassword: "Passwort zurücksetzen",
    resetUnavailable: "Das Zurücksetzen des Passworts ist vorübergehend nicht verfügbar. Bitte versuchen Sie es später erneut.",
    resetRateLimit: "Bitte warten Sie einen Moment, bevor Sie einen weiteren Link anfordern.",
    resetAcknowledgement: "Wenn für diese E-Mail-Adresse ein Konto besteht, erhalten Sie einen Link zum Zurücksetzen Ihres Passworts.",
    sendResetLink: "Link zum Zurücksetzen senden",
    backLogin: "Zurück zur Anmeldung",
    setNewPassword: "Neues Passwort festlegen",
    openingResetLink: "Link zum Zurücksetzen wird geöffnet…",
    invalidResetLink: "Dieser Link ist ungültig, abgelaufen oder wurde bereits verwendet.",
    resetConfigUnavailable: "Das Zurücksetzen des Passworts ist nicht verfügbar. Kontaktieren Sie das Team.",
    newPasswordForEmail: "Legen Sie ein neues Passwort für {email} fest.",
    passwordResetDone: "Ihr Passwort wurde zurückgesetzt. Sie können sich jetzt anmelden.",
    requestNewResetLink: "Neuen Link zum Zurücksetzen anfordern",
    differentPassword: "Wählen Sie ein Passwort, das sich von Ihrem aktuellen Passwort unterscheidet.",
    wrongCredentials: "Die E-Mail-Adresse oder das Passwort ist falsch.",
    emailNotVerified: "Bestätigen Sie vor der Anmeldung Ihre E-Mail-Adresse.",
    duplicateOrganization: "Ein Konto oder eine Organisation mit diesen Angaben ist bereits vorhanden.",
    organizationRequired: "Ihr Konto muss mit einer Organisation verknüpft sein.",
    invalidDateRange: "Das Startdatum darf nicht nach dem Enddatum liegen.",
    checkNotFound: "Die Geschäftspartnerprüfung wurde nicht gefunden.",
    tooManyAttempts: "Zu viele Versuche. Bitte versuchen Sie es später erneut.",
    invitationUnavailable: "Die Einladung konnte nicht gesendet werden.",
    invalidRequest: "Prüfen Sie Ihre Eingaben und versuchen Sie es erneut.",
    bmfSource: "BMF-Liste der Scheinunternehmen",
    hfuSource: "HFU-Liste",
    lookupTimedOut: "Nicht verfügbar · Die Quelle hat nicht rechtzeitig geantwortet",

    // Gespeicherte Prüfergebnisse
    backCheckHistory: 'Zurück zum Prüfverlauf',
    loadingCheck: 'Prüfung wird geladen…',
    hfuReferenceDate: 'HFU-Stichtag',
    employerCategory: 'Kategorie Arbeitgeber',
    soleProprietorCategory: 'Kategorie Ein-Personen-Unternehmen',
    listedStatus: 'Eingetragen',
    notListedStatus: 'Nicht eingetragen',

    // API-Fehlermeldungen
    serverUnavailable:
      'Der Server ist derzeit nicht erreichbar. Bitte versuchen Sie es später erneut.',
    genericError: 'Etwas ist schiefgelaufen. Bitte versuchen Sie es erneut.',
    unauthorized: 'Ihre Sitzung ist abgelaufen. Bitte melden Sie sich erneut an.',
    forbidden: 'Sie haben keine Berechtigung, diese Aktion auszuführen.',
    notFound: 'Die angeforderten Informationen wurden nicht gefunden.',

    // Prüfverlauf
    searchPlaceholder: 'Unternehmen suchen...',
    firmenbuchDemo: 'Firmenbuch-Demo – simulierte Daten',
    registryUnavailable: 'Registerprüfungen nicht verfügbar',
    validVatHistory: 'Gültige UID-Nummer',
    invalidVatHistory: 'Ungültige UID-Nummer',

    // Firmenbuch-Unternehmensdaten
    legalForm: 'Rechtsform',
    registeredOffice: 'Firmensitz',
    address: 'Adresse',
    registeredActivity: 'Eingetragene Geschäftstätigkeit',
    representatives: 'Vertretungsberechtigte Personen laut Auszug',

    // GISA-Gewerbeberechtigungen
    licenceActive: 'Aktiv',
    licenceInactive: 'Inaktiv',
    licenceUnknown: 'Status unbekannt',
    responsiblePerson: 'Verantwortliche Person',
    additionalDetailsUnavailable: 'Zusätzliche Angaben nicht verfügbar',

    // BMF-Ergebnisse
    bmfConfirmed: 'Bestätigter Treffer auf der BMF-Liste',
    bmfPossible: 'Möglicher Treffer auf der BMF-Liste · Überprüfung erforderlich',
    bmfNoMatch: 'Kein Treffer auf der BMF-Liste gefunden',

    // HFU-Ergebnisse
    hfuListed: 'Auf der HFU-Liste eingetragen',
    hfuNotListed: 'Nicht auf der HFU-Liste eingetragen',

    // GISA-Ergebnisse
    gisaActive: 'Aktive GISA-Gewerbeberechtigungen gefunden',
    gisaInactive: 'Inaktive GISA-Gewerbeberechtigung gefunden',
    gisaUnknown: 'Status der GISA-Gewerbeberechtigung unbekannt',
    gisaNoRecord: 'Keine GISA-Gewerbeberechtigungen gefunden',
    gisaAmbiguous: 'GISA konnte den Berechtigungsinhaber nicht eindeutig bestätigen',

    // Firmenbuch-Ergebnisse
    firmenbuchFound: 'Firmenbucheintrag gefunden',
    firmenbuchNoRecord: 'Kein Firmenbucheintrag gefunden',
    firmenbuchAmbiguous:
      'Firmenbuch konnte das Unternehmen nicht eindeutig bestätigen · Überprüfung erforderlich',

    sourceResultUnavailable: 'Quellenergebnis nicht verfügbar',

    // Partnerprüfung
    checkPartner: 'Geschäftspartner überprüfen',
    enterNumbers: 'Geben Sie eine oder beide Nummern ein.',
    vatNumber: 'Österreichische UID-Nummer',
    firmenbuchNumber: 'Firmenbuchnummer',
    checking: 'Wird geprüft…',
    runCheck: 'Prüfung starten',
    checkingSources: 'Die verfügbaren Quellen werden geprüft…',
    resultsFor: 'Ergebnisse für {identifier}',
    companyNameHFU: 'Firmenname (HFU)',
    companyAddressHFU: 'Adresse (HFU)',
    checkedOn: 'Geprüft am {date}',

    // Validierungsmeldungen
    enterIdentifier: 'Geben Sie eine UID- oder Firmenbuchnummer ein.',
    invalidVAT: 'Geben Sie ATU gefolgt von acht Ziffern ein, zum Beispiel ATU12345678.',
    invalidFirmenbuch: 'Geben Sie eine gültige Firmenbuchnummer ein, zum Beispiel 34160k.',
    sessionExpired: 'Ihre Sitzung ist abgelaufen. Melden Sie sich erneut an.',

    // Ergebnisse
    validVAT: 'Geprüft · Gültige UID-Nummer',
    invalidVATResult: 'Geprüft · Ungültige UID-Nummer',
    sourceUnavailable: 'Nicht verfügbar · Bitte später erneut versuchen',
    missingFirmenbuch: 'Firmenbuchnummer nicht angegeben.',
    missingVAT: 'UID-Nummer nicht angegeben.',
    notImplemented: 'Noch nicht implementiert',

    yourWorkspace: 'Ihr Arbeitsbereich',
    signedInAs: 'Angemeldet als',
    setPassword: 'Passwort festlegen',
    openingInvitation: 'Einladungslink wird geöffnet…',
    invalidInvitation: 'Öffnen Sie den Einladungslink, den Sie per E-Mail erhalten haben.',
    verificationUnavailable:
      'Die E-Mail-Bestätigung ist nicht verfügbar. Kontaktieren Sie das Team.',
    emailVerified: 'E-Mail-Adresse {email} wurde bestätigt.',
    newPassword: 'Neues Passwort',
    repeatPassword: 'Passwort wiederholen',
    saving: 'Wird gespeichert…',
    savePassword: 'Passwort speichern',
    passwordSaved: 'Ihr Passwort wurde gespeichert.',
    passwordsDoNotMatch: 'Die Passwörter stimmen nicht überein.',
    passwordSetupFailed:
      'Das Passwort konnte nicht festgelegt werden. Prüfen Sie die Passwortanforderungen oder fordern Sie einen neuen Link an.',
    passwordRetryFailed:
      'Das Passwort konnte nicht festgelegt werden. Bitte versuchen Sie es erneut.',

    homeTitle: 'Überprüfen Sie Ihre Geschäftspartner',
    homeDescription: 'Unternehmensprüfungen für die österreichische Baubranche.',

    // Anmeldung und Registrierung
    verifyEmail: 'Bestätigen Sie Ihre E-Mail-Adresse, bevor Sie ein Passwort festlegen.',
    firstName: 'Vorname',
    lastName: 'Nachname',
    workEmail: 'Geschäftliche E-Mail-Adresse',
    organizationNumber: 'Organisationsnummer',
    password: 'Passwort',
    sending: 'Wird gesendet…',
    continue: 'Weiter',
    loggingIn: 'Anmeldung läuft…',
    checkInbox: 'Prüfen Sie Ihren Posteingang auf den Bestätigungslink.',
    alreadyHaveAccount: 'Haben Sie bereits ein Konto?',
    newToBizPartnerCheck: 'Neu bei BizPartnerCheck?',

    workspace: 'Arbeitsbereich',
    login: 'Anmelden',
    logout: 'Abmelden',
    loggingOut: 'Abmeldung läuft…',
    register: 'Konto erstellen',
    backHome: 'Zurück zur Startseite',
    backWorkspace: 'Zurück zum Arbeitsbereich',

    checkHistory: 'Prüfverlauf',
    checkDetails: 'Prüfdetails',
    searchChecks: 'Prüfungen suchen und filtern',
    companySearch: 'Firmenname oder Kennnummer',
    fromDate: 'Von Datum',
    toDate: 'Bis Datum',
    overallResult: 'Gesamtergebnis',
    initiatingUser: 'Prüfung gestartet von',
    allResults: 'Alle Ergebnisse',
    allUsers: 'Alle Benutzer',

    noFindings: 'Keine Auffälligkeiten',
    reviewRequired: 'Überprüfung erforderlich',
    inconclusive: 'Nicht eindeutig',

    applyFilters: 'Filter anwenden',
    clearFilters: 'Filter zurücksetzen',
    loadingChecks: 'Prüfungen werden geladen…',
    noChecks: 'Keine Prüfungen gefunden. Bitte Filter ändern oder zurücksetzen.',

    // General messages
    loading: 'Wird geladen…',
    unavailable: 'Nicht verfügbar',
    error: 'Etwas ist schiefgelaufen. Bitte versuchen Sie es erneut.',
    save: 'Speichern',
    cancel: 'Abbrechen',
    confirm: 'Bestätigen',
  },
}

export function t(key, params = {}) {
  const selectedLanguage = language.value.startsWith('de') ? 'de' : 'en'

  let text = translations[selectedLanguage][key] ?? translations.en[key] ?? key

  for (const [name, value] of Object.entries(params)) {
    text = text.replaceAll(`{${name}}`, () => String(value))
  }

  return text
}

// Change the language when the user clicks EN or DE
export function setLanguage(newLanguage) {
  if (newLanguage === 'en' || newLanguage === 'de') {
    selectedLocale.value = newLanguage === 'de' ? 'de-DE' : 'en'
  }
}


export function localizeValidationMessage({ target }) {
  const { valueMissing, typeMismatch, tooShort } = target.validity
  if (valueMissing) {
    target.setCustomValidity(t('requiredField'))
  } else if (typeMismatch) {
    target.setCustomValidity(t('invalidEmail'))
  } else if (tooShort) {
    target.setCustomValidity(t('minimumLength', { length: target.minLength }))
  } else {
    target.setCustomValidity('')
  }
}

export function clearValidationMessage({ target }) {
  target.setCustomValidity('')
}
