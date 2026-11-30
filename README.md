# Mac dotfiles

Home and work Macs share a Zsh, Ghostty, Atuin, Git and Starship configuration. Chezmoi manages the files and desktop preferences. Homebrew Bundle manages the software in the selected profile’s `~/.Brewfile`.

## Set up a Mac

1. Install [Homebrew](https://brew.sh/) and run the installer’s printed `brew shellenv` command in your terminal. Install the two bootstrap tools with `brew install chezmoi bitwarden-cli`.
2. Run `chezmoi init edgard/dotfiles` and choose **home** or **work**. Set `repo=$(chezmoi git -- rev-parse --show-toplevel)` in this terminal.
3. Sign in with `bw login` if needed. On a replacement Mac, run `"$repo/tools/profile-vault" restore` to restore the shared age identity from Bitwarden. For an existing installation with legacy attachments, follow the migration below.
4. Run `"$repo/tools/setup-mac"` to apply the files and preferences, install declared packages and optionally configure Atuin. The Atuin prompt offers to import Zsh history and keeps the original history file. Install your existing **Iosevka Custom** font in Font Book for the configured Ghostty appearance.

## Everyday use

| Command | Behavior |
| --- | --- |
| `chezmoi apply` | Apply user files. Changed desktop preferences run once per content change. |
| `update` | Pull and apply dotfiles, update Homebrew, upgrade declared software, report software in undeclared categories, and review package removals. |
| `update install` | Install the active Brewfile through Homebrew Bundle. |
| `update cleanup` | Report extra software and show Homebrew’s removal confirmation. |
| `update --yes` or `update cleanup --yes` | Authorize removal without the interactive confirmation. |

Edit the single [Brewfile template](home/dot_Brewfile.tmpl) to change inventory. The resulting Brewfile works with native commands such as `brew bundle list --all --file="$HOME/.Brewfile"`. The App Store declarations are home-only.

Cleanup uses Bundle’s ordinary uninstall behavior. Confirming it also reconciles Homebrew’s trust store, including the declared Keepresso trust. For optional categories where the manifest declares nothing, the command lists the software Homebrew can discover and leaves it installed. An installed backend makes a category discoverable. Adding its first declaration brings other items in that category into native cleanup.

## Private files

Each Mac uses one real directory, `~/.config/local/profiles/home/` or `~/.config/local/profiles/work/`. Create local files and subdirectories there with private permissions. To add a file on the home Mac, for example:

```sh
umask 077
file="$HOME/.config/local/profiles/home/example.zsh"
chmod 600 "$file"
chezmoi add --encrypt -- "$file"
```

Use `chezmoi edit` on a managed file, or update its local contents and run `chezmoi add --encrypt` again. The repository records filenames and ciphertext. Both profiles use the original home identity at `~/.config/chezmoi/keys/home.txt` and its public recipient in `home.txt.pub`. The historical basename stays the same on the work Mac. Bitwarden holds one recovery attachment, `home.txt` in `_chezmoi_age_home`. Either Mac’s identity can decrypt both profiles. Chezmoi deploys only the active profile. Ordinary `chezmoi diff` hides decrypted contents. Check `chezmoi status` for drift.

Zsh reads profile `*.zsh` files in name order, then machine-local `~/.config/local/*.zsh`. Git reads the profile’s `gitconfig` and then `~/.config/local/gitconfig`. A byte-identical legacy copy loads once. Reapply after editing a formerly identical private Git override so the generated includes reflect the change. Switching profiles does not erase previously deployed files.

## Migrate an existing Mac

1. Update the source checkout to the refactor using Git or the release branch supplied for the rollout. Run `chezmoi init` directly to regenerate the configuration for the existing profile. This updates older work configurations that still point at `work.txt`. The old `update` command can continue running its old package logic after it changes the source tree, so use chezmoi directly for this cutover.
2. Run `repo=$(chezmoi git -- rev-parse --show-toplevel)`, then `"$repo/tools/profile-vault" migrate` in a private terminal. The helper uses the active profile, recovers the shared identity from `_chezmoi_age_home`, and verifies it against existing ciphertext in both profiles. An initial migration can establish the recovery attachment. The helper compares files from `_chezmoi_<profile>` with existing local files and encrypted sources before importing. A conflict names the file and stops the import. Reconcile conflicting versions privately before retrying. Original attachments and top-level files are retained.
3. Review `git -C "$repo" status`. Only encrypted files belong in the profile subtree. Commit the ciphertext for that profile once recovery verification succeeds. Run `chezmoi apply` and `update install`. Review the first `update cleanup` interactively on each Mac.
4. Existing unmodified Zsh fragments are retired on apply. Locally edited fragments remain on disk. Put any customizations you still want in `~/.config/local/*.zsh`. The migration clears the three old disk-image verification overrides and preserves unrelated preferences.

To import the work vault while using a home Mac, run `"$repo/tools/profile-vault" migrate --profile work`. The helper downloads the shared recovery identity and the `_chezmoi_work` attachments into a private temporary directory. It verifies each encrypted file against the original bytes and publishes the work ciphertext in the checkout. The real home profile, local overrides and existing recovery backup stay in place. Rerunning with identical attachments preserves the existing ciphertext. If older work ciphertext uses a different key, the helper stops so its original identity can be recovered before any conversion.

## Standalone backups

The manual [macOS](backups/setup-restic.sh) and [Windows](backups/setup-restic.ps1) installers support `install`, `uninstall`, `run` and `status`. They back up Documents through launchd or Task Scheduler. Kubernetes owns shared repository maintenance.

## Tests

On macOS, run `python3 -m unittest discover -s tests`. The fixtures use disposable home directories and stub destructive operations.
