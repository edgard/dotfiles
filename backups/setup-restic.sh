#!/bin/bash
set -euo pipefail

# Run as root. The launch daemon backs up the installing user's Documents at 03:00.
if [[ $EUID -ne 0 ]]; then
    echo "Usage: sudo $0 {install|uninstall|run|status}" >&2
    exit 1
fi

CONFIG_DIR="/Library/Application Support/restic-backup"
PASSWORD_FILE="$CONFIG_DIR/password"
BACKUP_SCRIPT="$CONFIG_DIR/restic-backup"
LOG_FILE="/Library/Logs/restic-backup.log"
PLIST_FILE="/Library/LaunchDaemons/com.restic.backup.plist"

install_backup() {
    local restic_bin target_home backup_path restic_host password snapshots
    if ! restic_bin=$(command -v restic); then
        echo "Install restic first with brew install restic." >&2
        return 1
    fi
    target_home=$(sudo -H -u "${SUDO_USER:-$USER}" /usr/bin/printenv HOME)
    backup_path="$target_home/Documents"
    restic_host=$(hostname -s | tr '[:upper:]' '[:lower:]')

    umask 077
    install -d -o root -g wheel -m 700 "$CONFIG_DIR" "$CONFIG_DIR/cache"
    touch "$LOG_FILE"
    chown root:wheel "$LOG_FILE"
    chmod 640 "$LOG_FILE"

    if [[ ! -f "$PASSWORD_FILE" ]]; then
        read -rsp "Enter restic repository password: " password
        echo
        if [[ -z "$password" ]]; then
            echo "Password cannot be empty." >&2
            return 1
        fi
        printf '%s' "$password" > "$PASSWORD_FILE"
    fi
    chown root:wheel "$PASSWORD_FILE"
    chmod 600 "$PASSWORD_FILE"

    cat > "$CONFIG_DIR/excludes.txt" <<'EXCLUDES'
.DS_Store
.Trash
.venv
node_modules
__pycache__
*.tmp
*.temp
EXCLUDES
    chown root:wheel "$CONFIG_DIR/excludes.txt"
    chmod 644 "$CONFIG_DIR/excludes.txt"

    # Only these install-time values are embedded. Both worker actions load
    # credentials from the restricted runtime directory when invoked.
    {
        echo '#!/bin/bash'
        echo 'set -euo pipefail'
        printf 'RESTIC_BIN=%q\n' "$restic_bin"
        printf 'RESTIC_HOSTNAME=%q\n' "$restic_host"
        printf 'BACKUP_PATH=%q\n' "$backup_path"
        printf 'CONFIG_DIR=%q\n' "$CONFIG_DIR"
        printf 'LOG_FILE=%q\n' "$LOG_FILE"
        cat <<'WORKER'

export HOME="/var/root"
export RESTIC_CACHE_DIR="$CONFIG_DIR/cache"
export RESTIC_PASSWORD_FILE="$CONFIG_DIR/password"
export RESTIC_REST_USERNAME="restic"
RESTIC_REST_PASSWORD=$(cat "$RESTIC_PASSWORD_FILE")
export RESTIC_REST_PASSWORD
export RESTIC_REPOSITORY="rest:http://restic.edgard.org:8000/"

if [[ ${1:-} == snapshots ]]; then
    exec "$RESTIC_BIN" --retry-lock 30m snapshots --host "$RESTIC_HOSTNAME" --path "$BACKUP_PATH" --json
fi

log() {
    printf '%s - %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" >> "$LOG_FILE"
}

log "Starting backup..."
if "$RESTIC_BIN" --retry-lock 30m backup \
    --host "$RESTIC_HOSTNAME" --tag documents \
    --exclude-file "$CONFIG_DIR/excludes.txt" --exclude-caches \
    --verbose "$BACKUP_PATH" >> "$LOG_FILE" 2>&1; then
    log "Backup complete."
else
    result=$?
    log "Backup failed with exit code $result"
    exit "$result"
fi
WORKER
    } > "$BACKUP_SCRIPT.new"
    chown root:wheel "$BACKUP_SCRIPT.new"
    chmod 700 "$BACKUP_SCRIPT.new"
    mv -f "$BACKUP_SCRIPT.new" "$BACKUP_SCRIPT"

    cat > "$PLIST_FILE" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.restic.backup</string>
    <key>ProgramArguments</key>
    <array><string>$BACKUP_SCRIPT</string></array>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key><integer>3</integer>
        <key>Minute</key><integer>0</integer>
    </dict>
    <key>StandardOutPath</key><string>$LOG_FILE</string>
    <key>StandardErrorPath</key><string>$LOG_FILE</string>
    <key>RunAtLoad</key><false/>
    <key>Nice</key><integer>10</integer>
    <key>LowPriorityIO</key><true/>
    <key>ProcessType</key><string>Background</string>
</dict>
</plist>
PLIST
    chown root:wheel "$PLIST_FILE"
    chmod 644 "$PLIST_FILE"
    launchctl unload "$PLIST_FILE" 2>/dev/null || true
    launchctl load "$PLIST_FILE"

    if [[ -d "$backup_path" ]] && snapshots=$("$BACKUP_SCRIPT" snapshots) &&
        [[ -n "$snapshots" && "$snapshots" != '[]' && "$snapshots" != 'null' ]]; then
        echo "Snapshots already exist for $backup_path. Skipping initial backup."
    else
        launchctl kickstart system/com.restic.backup
        echo "Initial backup started. See $LOG_FILE for progress."
    fi
    echo "Installed daily backup of $backup_path at 03:00."
}

uninstall_backup() {
    if [[ -f "$PLIST_FILE" ]]; then
        launchctl unload "$PLIST_FILE" 2>/dev/null || true
        rm -f "$PLIST_FILE"
    fi
    rm -rf "$CONFIG_DIR"
    rm -f "$LOG_FILE"
    echo "Removed the local restic backup installation."
}

case "${1:-}" in
    install) install_backup ;;
    uninstall) uninstall_backup ;;
    run)
        if [[ ! -x "$BACKUP_SCRIPT" ]]; then
            echo "Run install first." >&2
            exit 1
        fi
        exec "$BACKUP_SCRIPT"
        ;;
    status)
        launchctl print system/com.restic.backup || true
        if [[ -f "$LOG_FILE" ]]; then
            tail -n 50 "$LOG_FILE"
        fi
        ;;
    *)
        echo "Usage: sudo $0 {install|uninstall|run|status}" >&2
        exit 1
        ;;
esac
