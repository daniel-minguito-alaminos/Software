# BizPartnerCheck frontend

Vue and Vite frontend with a construction blueprint homepage and matching login and registration forms.

Use the Node.js version specified in package.json. From this folder in Windows PowerShell:

    npm.cmd ci
    npm.cmd run dev

Open the Local URL shown in the terminal. Run npm.cmd run build to produce dist/.
Configure the host to serve index.html for client-side routes such as /login and /register.

## Password reset (BIZ-44)

The **Forgot password?** link on `/login` sends a request to Supabase Auth.
The email link opens `/reset-password`, where the user sets a new password.
This flow uses the Supabase accounts created through registration.

- Set `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` in `frontend/.env.local`
  for development and in the environment that builds the deployed frontend.
- In Supabase, open **Authentication → URL Configuration** and allow the exact
  reset page URLs for the environments you use. For the default local Vite port
  use `http://localhost:5173/reset-password`. For Azure use
  `https://bizpartnercheck-imc.spaincentral.cloudapp.azure.com/reset-password`.
  Keep the existing invitation redirect in the list too.
- The Supabase **Reset password** email template should link to `{{ .ConfirmationURL }}`.
  The deployed frontend must serve `index.html` for a direct visit to `/reset-password`.

To verify with a registered test account, request a link while signed out, set a
new password, then try logging in with the old and new passwords. Open the same
email link again and check that the page offers to request a new link. Repeat with
an expired link and an unregistered email address. Use an inbox that can receive
email from your Supabase project's mail configuration.

### BIZ-68 registry timestamps

New and reopened results display recorded times in the Austrian time zone (Europe/Vienna), with an explicit zone suffix. The BMF reference-data retrieval time is shown separately, including when reopening a record that contains the earlier dataset timestamp field. Failed lookups with a recorded time are labelled as attempts. Skipped lookups and missing times show **Not available**.

Run `node --test tests/registry-timestamps.test.mjs` from the frontend folder.

### BIZ-69 manual check validation

The workspace accepts an Austrian VAT/UID number, a Firmenbuch number, or both. Leaving both empty shows a form message. An invalid value shows an example next to that input and prevents the lookup. Structured API validation errors appear beside the matching input. The submitted text stays visible so users can correct it. Missing registry input is shown with the eligible results and identifies the relevant field in the manual form.

### Export a saved WebApp check (FR-23)

Open a saved check in **Check history** and choose **Export check report (PDF)**. The report uses the selected interface language and recorded timestamps in the Austrian time zone. It includes the submitted identifiers, original summary, individual registry results and separate BMF reference-data time. Earlier check records display unavailable values for fields they did not capture.

### Internal review of a saved WebApp check (FR-44)

From **Check history**, a Review User or Organization Admin can save one shared internal reference and one shared review note per check in **Internal review**. These fields can be edited or cleared without changing the recorded findings. The report contains the original evidence and the review stays in the workspace. Deleting a check also deletes its review.
