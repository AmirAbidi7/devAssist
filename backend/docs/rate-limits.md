# Rate Limits

## Default limits

The default API limit is 600 requests per minute per API key on the Starter plan, 6,000 per minute on Pro, and 60,000 per minute on Enterprise. Limits are measured over a sliding one-minute window.

## Rate limit headers

Every response includes `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset` headers. The reset header is a Unix timestamp, in seconds, showing when the current window resets.

## What happens when you exceed a limit

Requests over the limit receive a `429` response with a `Retry-After` header. Clients should wait for the interval in `Retry-After` and then retry with exponential backoff rather than retrying immediately.
