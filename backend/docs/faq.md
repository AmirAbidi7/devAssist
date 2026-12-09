# Frequently Asked Questions

## Can I use DevAssist from CI?

Yes. Create a service account token, set it as the `DEVASSIST_TOKEN` environment variable in your CI system, and run the CLI normally. Service account tokens are scoped to one workspace.

## How long are logs kept?

Logs are kept for 7 days on the Starter plan and 30 days on Pro and Enterprise plans.

## Does DevAssist support monorepos?

Yes. Run `devassist init` in each package directory, or pass `--project path/to/package` to `devassist deploy`. Each project gets its own `.devassist.toml`.

## What regions are available?

Deployments run in the `us-east` and `eu-west` regions. A workspace is pinned to one region, chosen when you create it, and cannot be moved later.
