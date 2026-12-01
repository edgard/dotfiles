# Mac dotfiles

These Macs share a Zsh, Ghostty, Atuin, Git and Starship configuration. Chezmoi manages the files and desktop preferences. Homebrew Bundle manages the software in the selected profile’s `~/.Brewfile`.

## Set up a Mac

1. Install [Homebrew](https://brew.sh/) and run the installer’s printed `brew shellenv` command in your terminal. Install the two bootstrap tools with `brew install chezmoi bitwarden-cli`.
2. Run `chezmoi init edgard/dotfiles` and enter a profile name, such as `work` or `laptop`. Press Enter for `home`. Chezmoi remembers the name on this Mac. Set `repo=$(chezmoi git -- rev-parse --show-toplevel)` in this terminal.
3. Sign in to Bitwarden with `bw login` if needed. Run `"$repo/tools/restore-age-key"` in your terminal to recover the shared age key and verify it against the encrypted files.
4. Run `"$repo/tools/setup-mac"` to apply the files and preferences, install declared packages and optionally configure Atuin. The Atuin prompt offers to import Zsh history and keeps the original history file. Install your existing **Iosevka Custom** font in Font Book for the configured Ghostty appearance.

## Everyday use

| Command | Behavior |
| --- | --- |
| `chezmoi apply` | Apply user files. Changed desktop preferences run once per content change. |
| `update` | Pull and apply dotfiles, update Homebrew, upgrade declared software, report software in undeclared categories, and review package removals. |
| `update install` | Install the active Brewfile through Homebrew Bundle. |
| `update cleanup` | Report extra software and show Homebrew’s removal confirmation. |
| `update --yes` or `update cleanup --yes` | Authorize removal without the interactive confirmation. |

Edit the single [Brewfile template](home/dot_Brewfile.tmpl) to change inventory. New profile names use the shared packages. The `home` and `work` profiles each add their own packages, including App Store apps on `home`. The resulting Brewfile works with native commands such as `brew bundle list --all --file="$HOME/.Brewfile"`.

Cleanup uses Bundle’s ordinary uninstall behavior. Confirming it also reconciles Homebrew’s trust store, including the declared Keepresso trust. For optional categories where the manifest declares nothing, the command lists the software Homebrew can discover and leaves it installed. An installed backend makes a category discoverable. Adding its first declaration brings other items in that category into native cleanup.

## Private files

Each profile uses its own directory under `~/.config/local/profiles/`. To add the first private file to the active profile, create its directory and file with `umask 077`, then add the file with encryption.

```sh
umask 077
profile=$(chezmoi execute-template '{{ .profile }}')
mkdir -p "$HOME/.config/local/profiles/$profile"
file="$HOME/.config/local/profiles/$profile/example.zsh"
vi "$file"
chmod 600 "$file"
chezmoi add --encrypt -- "$file"
```

Use `chezmoi edit --apply` on a managed file, or update its local contents and run `chezmoi add --encrypt` again. The repository records filenames and ciphertext. All profiles use the shared age key at `~/.config/chezmoi/keys/home.txt` and the public recipient in `home.txt.pub`. The recovery attachment is `home.txt` in the Bitwarden item `_chezmoi_age_home`. Chezmoi deploys only the active profile. Ordinary `chezmoi diff` hides decrypted contents. Check `chezmoi status` for drift.

Zsh reads profile `*.zsh` files in name order, then machine-local `~/.config/local/*.zsh`. Git reads the profile’s `gitconfig` and then `~/.config/local/gitconfig`. Identical same-name files load once. Run `chezmoi apply` after changing either Git file so the include list reflects both copies.

## Standalone backups

The manual [macOS](backups/setup-restic.sh) and [Windows](backups/setup-restic.ps1) installers support `install`, `uninstall`, `run` and `status`. They back up Documents through launchd or Task Scheduler. Kubernetes owns shared repository maintenance.

## Tests

On macOS, run `python3 -m unittest discover -s tests`. The fixtures use disposable home directories and stub destructive operations.
