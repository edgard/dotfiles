# Back up and restore Documents with Kopia

Kopia backs up the installing user’s `Documents` directory to the homelab daily at 03:00 local time. Each machine uses its own `documents@hostname` identity in the shared repository at `backups.edgard.org:443`, bucket `backups`, prefix `workstations/`. The homelab initializes the repository, sets retention, runs maintenance and mirrors it to B2.

## Install a backup job

Run the commands below from the repository root. Enrollment requires private network access and the 1Password CLI. On a new machine, run `op account add` once as the user who owns Documents, using the account with access to `op://Homelab/backup_workstations`. If the CLI tries to open the desktop app during account setup, set `OP_BIOMETRIC_UNLOCK_ENABLED` to `false` in that terminal and retry. On Windows, use the same elevated PowerShell window for account setup and installation. The installer reuses an active CLI session or prompts for sign-in, then reads `access_key_id`, `secret_access_key` and `repository_password`. Scheduled backups run independently of 1Password. [1Password CLI manual sign-in](https://www.1password.dev/cli/sign-in-manually)

| Platform | Install and verify |
| --- | --- |
| macOS | Install `kopia` with Homebrew (included in the home profile). From the account that owns Documents, run `./backups/setup-kopia.sh install`. It requests sudo and installs a system launch daemon. Grant the installed `/Library/Application Support/kopia-documents/kopia` access to Documents under **System Settings → Privacy & Security → Full Disk Access** if macOS requires it. Run `./backups/setup-kopia.sh run`, then `./backups/setup-kopia.sh status` to see the last exit status and log. |
| Windows | Install the CLI with `winget install -e --id Kopia.KopiaCLI` and install the 1Password CLI if needed. Open PowerShell as Administrator under the account whose Documents you want, then run `.\backups\setup-kopia.ps1 install`. Installation starts the SYSTEM task immediately. Use `.\backups\setup-kopia.ps1 status` to check its last result and log. |

Both `run` commands trigger the installed job asynchronously. Confirm a successful scheduled run while logged out, check each source’s file count and byte total, and restore one known file locally and from the B2 mirror. Rerun `install` after changing the local credentials, Documents location or CLI version. `uninstall` removes that machine’s Kopia job and local credentials.

## Restore a file

For recovery, start with a fresh Kopia configuration and an empty cache in a private directory. Supply `KOPIA_PASSWORD` from `backup_workstations/repository_password`. Set `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` for the chosen endpoint. Local recovery uses the workstation S3 fields above, region `us-east-1` and prefix `workstations/`. B2 recovery uses `backup_b2/key_id`, `backup_b2/application_key`, `backup_b2/bucket` and its regional S3 endpoint. The homelab uses this same bucket-scoped key for replication. Kopia’s `--readonly` applies to the recovery connection.

An interrupted or ongoing mirror can leave the current B2 view between two recovery points. Select a verified mirror receipt, stage the `workstations/` prefix from that point in time and check the staged files before opening the repository. Use `recovery/<uuid>/workstations/` when staging inside the same B2 bucket, or `workstations/` on a separate scratch endpoint with its own credentials. [Home Ops point-in-time recovery procedure](https://github.com/edgard/home-ops/blob/master/docs/wiki/operations/velero-recovery.md#select-a-verified-b2-generation)

Pick the snapshot’s root object ID from the listing, then restore into an empty directory. Substitute the endpoint, bucket and full repository prefix, including its trailing slash.

```text
kopia --config-file="<recovery-config>" --no-persist-credentials repository connect s3 --readonly --cache-directory="<empty-private-cache>" --endpoint="<host:port>" --region="<region>" --bucket="<bucket>" --prefix="<repository-prefix>/"
kopia --config-file="<recovery-config>" snapshot list --all
kopia --config-file="<recovery-config>" snapshot restore "<root-object-id>/<file>" "<empty-target>/<file>"
```

Compare the recovered file with its recorded checksum. Clear the exported credentials and remove the private recovery configuration and cache when finished. [Kopia S3 connection options](https://kopia.io/docs/reference/command-line/common/repository-connect-s3/) · [Restoring a snapshot](https://kopia.io/docs/reference/command-line/common/snapshot-restore/)
