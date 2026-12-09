# Authentication

## Signing in

Sign in with `devassist login`. The command opens your browser, and after you approve access it stores a refresh token in your operating system keychain. Sessions last 30 days.

## Access tokens

Access tokens last 60 minutes. When an access token expires, the CLI silently uses the refresh token to mint a new one, so you are not prompted again unless the refresh token itself has expired.

## Service accounts

Service accounts are for CI pipelines. Create one under Settings > Service accounts, and set its token as the `DEVASSIST_TOKEN` environment variable. Service account tokens do not expire, but they can be scoped to a single workspace.
