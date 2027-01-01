# Contributing to Mac dotfiles

## Report a problem or suggest a change

Search [existing issues](https://github.com/edgard/dotfiles/issues) first. Use the
[bug report or feature request form](https://github.com/edgard/dotfiles/issues/new/choose)
for public feedback. For a suspected vulnerability, follow the
[security policy](SECURITY.md) and report it privately.

Follow the [code of conduct](https://github.com/edgard/.github/blob/master/CODE_OF_CONDUCT.md) in project discussions.

## Open a pull request

Follow the [shared PR and title guidelines](https://github.com/edgard/.github/blob/master/CONTRIBUTING.md#open-a-pull-request).
The PR title becomes the squash commit subject. CI checks it again after edits.

Before merging, bring the branch up to date, resolve review conversations
and wait for the [required `Quality Gate`](.github/workflows/ci.yml) to pass.

Name the affected profiles and platforms. Describe any change to existing files,
installed software, scheduled jobs or backup behavior.

## Get started

Use synthetic profiles and disposable home directories for tests. You can
run the suite without applying the dotfiles to your account, enrolling a
backup job or recovering a real age key.

## Developer commands

Install [Task](https://taskfile.dev/installation/) (`brew install go-task` on macOS).
On macOS, run `task setup` to install age and chezmoi. Run `task check`
for both script syntax checks (`task lint`) and synthetic profile tests
(`task test`). No profile is applied.
Use `task --list` for the available commands.

## Check your change

On macOS, install `age` and `chezmoi` with Homebrew and run the suite from
the repository root with Python 3.

```sh
brew install age chezmoi
python3 -B -m unittest discover -s tests
```

Check for skipped tests. [CI](.github/workflows/ci.yml) requires every test
to run on macOS. For Windows backup changes, report which PowerShell checks
you ran and any behavior that still needs a Windows machine.

## Check workflows

Follow the [shared workflow checks](https://github.com/edgard/.github/blob/master/CONTRIBUTING.md#check-workflows).
The [PR workflow](.github/workflows/ci.yml) pins the shared checks and keeps
this project’s tests and Quality Gate local.
