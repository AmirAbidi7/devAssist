# Deployments

## Deploying your application

Run `devassist deploy` to build and release the current project. By default it deploys to the `development` environment; pass `--env production` for production. A deployment typically takes two to four minutes.

## Rollbacks

If a deployment misbehaves, run `devassist rollback` to return to the previous release. Rollbacks are instant because the previous release is kept warm. You can roll back at most 10 releases.

## Environment variables

Set environment variables with `devassist env set KEY=value --env production`. Changes take effect on the next deployment, not immediately, so redeploy after changing a variable.
