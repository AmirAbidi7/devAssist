# CLI Reference

## devassist deploy

`devassist deploy [--env NAME]` builds and releases the current project. Add `--yes` to skip the confirmation prompt in scripts and CI.

## devassist logs

`devassist logs [--tail N]` prints application logs. `--tail` controls how many recent lines are shown and defaults to 100. Logs are retained for 7 days on Starter and 30 days on Pro.

## devassist env

`devassist env set KEY=value` and `devassist env unset KEY` manage environment variables for an environment. Changes apply on the next deployment.

## devassist doctor

`devassist doctor` checks credentials, configuration, and connectivity, and prints a report of what passed and what failed.
