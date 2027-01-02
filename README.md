# Mac dotfiles

My Zsh, Rex, Atuin, Git and Starship configuration. Chezmoi manages the
files and macOS preferences. Homebrew Bundle installs the packages for each
[profile](docs/profiles.md).

## Set up a Mac

These commands apply my desktop preferences and require access to my
1Password recovery file. To reuse parts of the setup, start with the
[templates](home) and [Brewfile](home/dot_Brewfile.tmpl).

Install [Homebrew](https://brew.sh/) and run the `brew shellenv` command it prints.
Then choose a profile when Chezmoi prompts. Press Enter for `home`, or enter
a name such as `work` or `laptop`.

```sh
brew install age chezmoi
brew install --cask 1password-cli
chezmoi init edgard/dotfiles
repo=$(chezmoi git -- rev-parse --show-toplevel)
```

For CLI-only access, run `eval "$(op account add --signin)"` in the same terminal.
If you use the desktop app, unlock it and enable **Settings → Developer →
Integrate with 1Password CLI**.

```sh
"$repo/tools/restore-age-key"
"$repo/tools/setup-mac"
```

The first command verifies the key against every profile. The second applies
the selected profile, installs its packages and offers to import Zsh history
into Atuin. Install **Iosevka Custom** in Font Book before opening Rex.

## Everyday use

| Command | What it does |
| --- | --- |
| `chezmoi apply` | Apply file and preference changes. |
| `update` | Pull and apply dotfiles, update Homebrew and packages, then review removals. |
| `update install` | Install the active Brewfile without removing packages. |
| `update cleanup` | Review extra software and confirm removals. |

Adding `--yes` to `update` or `update cleanup` authorizes removals without
confirmation. See [profiles and private files](docs/profiles.md) before
changing package groups or adding encrypted files.

## Standalone backups

[Kopia setup and recovery](backups/kopia.md) covers daily Documents backups on
macOS and Windows. Enrollment is separate from dotfiles setup.

## Tests

With Task and Python 3 on macOS, run `task setup` and `task check`.
Tests use disposable homes. Keep private profiles, keys and backup data out
of reports.

[Contributing](https://github.com/edgard/.github/blob/master/CONTRIBUTING.md) · [Security policy](https://github.com/edgard/.github/blob/master/SECURITY.md) · [Report a vulnerability privately](https://github.com/edgard/dotfiles/security/advisories/new)
