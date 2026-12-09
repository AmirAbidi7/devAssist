# Getting Started with DevAssist

## Installation

Install the DevAssist CLI with `pip install devassist-cli`, then run `devassist login` to authenticate in your browser. You need Python 3.10 or newer.

## Your first project

Run `devassist init` inside a repository to create a `.devassist.toml` file. This file records your workspace name and the default environment, which is `development` unless you pass `--env production`.

## Verifying the installation

Run `devassist doctor` to check that your credentials, configuration file, and network connection are all working. A healthy installation prints `All checks passed`.
