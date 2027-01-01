# Contributing to Mac dotfiles

## Report a problem or suggest a change

Search [existing issues](https://github.com/edgard/dotfiles/issues) first. Use the
[bug report or feature request form](https://github.com/edgard/dotfiles/issues/new/choose)
for public feedback. For a suspected vulnerability, follow the
[security policy](SECURITY.md) and report it privately.

Follow the [code of conduct](CODE_OF_CONDUCT.md) in project discussions.

## Open a pull request

Use a [Conventional Commit](https://www.conventionalcommits.org/) title such as
`fix(api): handle missing inputs` or `docs: explain setup`. The title becomes the
squash commit subject. Choose `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`,
`refactor`, `revert`, `style` or `test`. A scope is optional. Put `!` before
the colon for a breaking change. CI checks the title again after edits.

Work on a branch based on `master`. Keep the change focused, explain why
it helps and link any related issue. Open the PR against `master`. In the PR
template, record what you tested and any checks you could not run.

Before merging, bring the branch up to date, resolve review conversations
and wait for the [required `Quality Gate`](.github/workflows/ci.yml) to pass.

Name the affected profiles and platforms. Describe any change to existing files,
installed software, scheduled jobs or backup behavior.

## Get started

Use synthetic profiles and disposable home directories for tests. You can
run the suite without applying the dotfiles to your account, enrolling a
backup job or recovering a real age key.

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

Run `actionlint -shellcheck shellcheck` and
`zizmor --offline --min-severity medium .github` from the repository root.
Quality Gate requires both checks. The [PR workflow](.github/workflows/ci.yml)
pins the tool images by digest.
