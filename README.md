# Mac dotfiles

These Macs share a Zsh, Rex, Atuin, Git and Starship configuration. Chezmoi manages the files and desktop preferences. Homebrew Bundle manages the software in the selected profile’s `~/.Brewfile`.

## Set up a Mac

1. Install [Homebrew](https://brew.sh/) and run the installer’s printed `brew shellenv` command in your terminal. Run `brew install age chezmoi` and `brew install --cask 1password-cli`.
2. Run `chezmoi init edgard/dotfiles` and enter a profile name, such as `work` or `laptop`. Press Enter for `home`. Chezmoi remembers the name on this Mac. Set `repo=$(chezmoi git -- rev-parse --show-toplevel)` in this terminal.
3. Give the CLI access to the 1Password account that holds the recovery file. For CLI-only setup on a new Mac, run `eval "$(op account add --signin)"` and follow the prompts. If you already use the 1Password desktop app, unlock it and enable **Settings → Developer → Integrate with 1Password CLI** to authorize the recovery command through the app.
4. Run `"$repo/tools/restore-age-key"` in that terminal to recover the shared age key from 1Password and verify it against every profile’s encrypted files.
5. Run `"$repo/tools/setup-mac"` to apply the files and preferences, install declared packages and optionally configure Atuin. The Atuin prompt offers to import Zsh history and keeps the original history file. Install your existing **Iosevka Custom** font in Font Book before opening Rex.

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

Chezmoi applies [Rex preferences](home/.chezmoiscripts/run_onchange_after_50-rex-preferences.sh.tmpl) when the script changes. Reopen Rex to pick up appearance changes.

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

Use `chezmoi edit --apply` on a managed file, or update its local contents and run `chezmoi add --encrypt` again. The repository records filenames and ciphertext. All profiles use the shared age key at `~/.config/chezmoi/keys/home.txt` and the public recipient in `home.txt.pub`. Store a copy of the existing key as the 1Password file attachment at `op://Private/_chezmoi_age_home/home.txt`. Chezmoi deploys only the active profile. Ordinary `chezmoi diff` hides decrypted contents. Check `chezmoi status` for drift.

Zsh reads profile `*.zsh` files in name order, then machine-local `~/.config/local/*.zsh`. Git reads the profile’s `gitconfig` and then `~/.config/local/gitconfig`. Identical same-name files load once. Run `chezmoi apply` after changing either Git file so the include list reflects both copies.

## Standalone backups

Kopia backs up the installing user’s `Documents` directory to the homelab daily at 03:00 local time. Each machine uses its own `documents@hostname` identity in the shared repository at `backups.edgard.org:443`, bucket `backups`, prefix `workstations/`. The homelab initializes the repository, sets retention, runs maintenance and mirrors it to B2.

Enrollment requires private network access and the 1Password CLI. On a new machine, run `op account add` once as the user who owns Documents, using the account with access to `op://Homelab/backup_workstations`. If the CLI tries to open the desktop app during account setup, set `OP_BIOMETRIC_UNLOCK_ENABLED` to `false` in that terminal and retry. On Windows, use the same elevated PowerShell window for account setup and installation. The installer reuses an active CLI session or prompts for sign-in, then reads `access_key_id`, `secret_access_key` and `repository_password`. Scheduled backups run independently of 1Password. [1Password CLI manual sign-in](https://www.1password.dev/cli/sign-in-manually)

| Platform | Install and verify |
| --- | --- |
| macOS | Install `kopia` with Homebrew (included in the home profile). From the account that owns Documents, run `./backups/setup-kopia.sh install`. It requests sudo and installs a system launch daemon. Grant the installed `/Library/Application Support/kopia-documents/kopia` access to Documents under **System Settings → Privacy & Security → Full Disk Access** if macOS requires it. Run `./backups/setup-kopia.sh run`, then `./backups/setup-kopia.sh status` to see the last exit status and log. |
| Windows | Install the CLI with `winget install -e --id Kopia.KopiaCLI` and install the 1Password CLI if needed. Open PowerShell as Administrator under the account whose Documents you want, then run `.\backups\setup-kopia.ps1 install`. Installation starts the SYSTEM task immediately. Use `.\backups\setup-kopia.ps1 status` to check its last result and log. |

Both `run` commands trigger the installed job asynchronously. Confirm a successful scheduled run while logged out, check each source’s file count and byte total, and restore one known file locally and from the B2 mirror. Rerun `install` after changing the local credentials, Documents location or CLI version. `uninstall` removes that machine’s Kopia job and local credentials.

For recovery, start with a fresh Kopia configuration and an empty cache in a private directory. Supply `KOPIA_PASSWORD` from `backup_workstations/repository_password`. Set `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` for the chosen endpoint. Local recovery uses the workstation S3 fields above, region `us-east-1` and prefix `workstations/`. B2 recovery uses `backup_b2/key_id`, `backup_b2/application_key`, `backup_b2/bucket` and its regional S3 endpoint. The homelab uses this same bucket-scoped key for replication. Kopia’s `--readonly` applies to the recovery connection.

An interrupted or ongoing mirror can leave the current B2 view between two recovery points. Select a verified mirror receipt, stage the `workstations/` prefix from that point in time and check the staged files before opening the repository. Use `recovery/<uuid>/workstations/` when staging inside the same B2 bucket, or `workstations/` on a separate scratch endpoint with its own credentials. [Home Ops point-in-time recovery procedure](https://github.com/edgard/home-ops/blob/master/docs/wiki/operations/velero-recovery.md#select-a-verified-b2-generation)

Pick the snapshot’s root object ID from the listing, then restore into an empty directory. Substitute the endpoint, bucket and full repository prefix, including its trailing slash.

```text
kopia --config-file="<recovery-config>" --no-persist-credentials repository connect s3 --readonly --cache-directory="<empty-private-cache>" --endpoint="<host:port>" --region="<region>" --bucket="<bucket>" --prefix="<repository-prefix>/"
kopia --config-file="<recovery-config>" snapshot list --all
kopia --config-file="<recovery-config>" snapshot restore "<root-object-id>/<file>" "<empty-target>/<file>"
```

Compare the recovered file with its recorded checksum. Clear the exported credentials and remove the private recovery configuration and cache when finished. [Kopia S3 connection options](https://kopia.io/docs/reference/command-line/common/repository-connect-s3/) · [Restoring a snapshot](https://kopia.io/docs/reference/command-line/common/snapshot-restore/)

## Tests

Follow the [shared contribution guide](https://github.com/edgard/.github/blob/master/CONTRIBUTING.md) and [security policy](https://github.com/edgard/.github/blob/master/SECURITY.md).
[Report a vulnerability privately](https://github.com/edgard/dotfiles/security/advisories/new).
Use a disposable home directory and sample files. Omit private paths,
encrypted profiles, decrypted contents, age keys, backup credentials and
1Password data.

Name the affected profiles and platforms. Describe changes to installed software,
existing files, scheduled jobs and backup behavior. For Windows backup changes,
list the PowerShell checks you ran and any unverified behavior.

On macOS, install Task and run `task setup` to install age, chezmoi and
ShellCheck. With Python 3 available, run `task check` for shell lint, script
syntax and synthetic tests. Windows CI parses the Kopia installer with Windows
PowerShell without invoking it. Edit dependency updates in [the repository policy](.renovate.json).
CI requires every test to run. The suite never applies your profile or enrolls a backup job.

GitHub runs CodeQL for GitHub Actions and Python. When adding a language or
removing its last source file, check the analyses on the pull request and
on `master` after merging. Keep the [required languages in home-ops](https://github.com/edgard/home-ops/blob/master/terraform/github/policies.tf)
in sync with the sources.

For focused tests use `python3 -B -m unittest discover -s tests`. The fixtures use disposable home directories and stub destructive operations.
