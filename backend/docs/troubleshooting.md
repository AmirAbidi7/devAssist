# Troubleshooting

## Deployments timing out

Deployments that exceed 10 minutes are cancelled and marked as timed out. The most common cause is a build step waiting for input or network access; run builds with `--offline` disabled only if your build genuinely needs the network.

## Authentication loops

If `devassist login` keeps reopening the browser, your refresh token has been revoked or your system clock is wrong. Run `devassist logout` and log in again, and check that your clock is synchronized.

## Webhooks not arriving

First check the delivery log under Settings > Webhooks, which shows the status code your endpoint returned. If there are no deliveries at all, confirm the webhook is enabled and that your URL is publicly reachable over HTTPS.
