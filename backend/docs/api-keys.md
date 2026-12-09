# API Keys

## Creating an API key

Open Settings > API keys and choose **Create key**. Pick a name, choose whether the key can read only or also write, and copy the key immediately — it is shown only once.

## Rotating an API key

To rotate a key, open Settings > API keys, select the key, and choose **Rotate**. Rotation creates a new secret and starts a 24-hour grace period during which the old secret still works, so you can deploy the new one without downtime. After 24 hours the old secret stops working.

## Revoking a key

Choose **Revoke** on the key's page to disable it immediately. Revocation takes effect within about 30 seconds, and requests using a revoked key receive a `401` response.
