# Webhooks

## Registering a webhook

Create a webhook under Settings > Webhooks by giving it a URL and choosing which events it receives, such as `deployment.succeeded` or `deployment.failed`. DevAssist sends events as JSON `POST` requests.

## Verifying signatures

Every webhook request carries an `X-DevAssist-Signature` header containing an HMAC-SHA256 signature of the raw request body, computed with your webhook's signing secret. Always verify this signature before trusting a payload, and reject requests whose signature does not match.

## Retries

If your endpoint returns a non-2xx status, DevAssist retries the delivery with exponential backoff for up to 24 hours. After that the event is marked as failed and can be resent manually from the dashboard.
