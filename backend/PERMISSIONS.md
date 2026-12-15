# BizPartnerCheck permissions

| Operation | Super Admin | Organization Admin | Request User | Review User |
| --- | --- | --- | --- | --- |
| Initiate a manual check | | Own organization | Own organization | |
| Review saved manual checks | | Own organization | | Own organization |
| Add or remove Request and Review Users | | Own organization | | |
| View the system user directory | All organizations | | | |
| Create, list and revoke API tokens | | Own organization | | |
| Delete saved checks and associated evidence | | Own organization | | |

The result of a new manual check is shown to the person who ran it. Opening saved history and details requires review permission. An integration bearer token can run and retrieve combined checks for its own organization. Housekeeping of API-created checks requires an Organization Admin's signed-in browser session. A Super Admin can view the system user directory. System-wide deletion requires a separate team decision.

FastAPI derives the permissions from the current database user on every protected request. Vue uses the permissions returned by the login and session endpoints to show the corresponding controls. A missing or inactive session returns HTTP 401. A forbidden action returns HTTP 403. A check, membership or token belonging to another organization is inaccessible by ID and returns HTTP 404.

## Memberships

An Organization Admin can invite Request and Review Users through Supabase. Users receive the existing invitation flow and are verified when they sign in after setting a password. Removing a user immediately deactivates their application membership and invalidates existing application sessions. The user row is kept for references from check history. Adding the same inactive user back to the same organization restores access after a fresh sign-in. A pending user can use an existing valid invitation. For an expired pending invitation, use the existing Supabase account recovery or resend flow for that identity. An email already assigned to another organization is never reassigned by this operation.

## Dedicated Super Admin account

Create and confirm a dedicated user in the same Supabase project used by BizPartnerCheck. Copy that user's email and Auth user UUID from Supabase Authentication. From the backend directory on the server, using its application environment, run:

```sh
python -m scripts.provision_super_admin admin@example.org SUPABASE_USER_UUID
```

Use the existing site login with the dedicated Supabase account. Public registration rejects any supplied role and assigns Organization Admin to the newly registered organization's owner. The provisioning script accepts no passwords or service keys and refuses to overwrite an existing application identity.

## Deployment

Apply the Alembic migration before restarting FastAPI with the updated code. It preserves existing roles, starts active memberships at session version zero, and keeps unrelated sessions valid. Use the existing production Supabase invites and frontend environment variables. Rebuild the Vue frontend after updating the backend.
