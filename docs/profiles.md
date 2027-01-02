# Mac profiles

Chezmoi remembers the name you enter during `chezmoi init`. Each Mac
deploys one profile at a time.

## Packages and preferences

Edit the [Brewfile template](../home/dot_Brewfile.tmpl) to change inventory. New profile names use the shared packages. The `home` and `work` profiles each add their own packages, including App Store apps on `home`. The resulting Brewfile works with native commands such as `brew bundle list --all --file="$HOME/.Brewfile"`.

Cleanup uses Bundle’s ordinary uninstall behavior. Confirming it also reconciles Homebrew’s trust store, including the declared Keepresso trust. For optional categories where the manifest declares nothing, the command lists the software Homebrew can discover and leaves it installed. An installed backend makes a category discoverable. Adding its first declaration brings other items in that category into native cleanup.

Chezmoi applies [Rex preferences](../home/.chezmoiscripts/run_onchange_after_50-rex-preferences.sh.tmpl) when the script changes. Reopen Rex to pick up appearance changes.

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
