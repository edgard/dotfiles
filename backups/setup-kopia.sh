#!/bin/bash
set -euo pipefail
umask 077

runtime='/Library/Application Support/kopia-documents'
label=org.edgard.kopia-documents
plist="/Library/LaunchDaemons/$label.plist"
logfile='/Library/Logs/kopia-documents.log'

# Install reads 1Password as the signed-in user. Only the privileged worker
# receives the credentials over stdin. launchd never needs access to 1Password.
enroll() {
    if [[ $EUID -eq 0 ]]; then
        echo 'Run install from the account whose Documents should be backed up.' >&2
        return 1
    fi
    local binary key secret password signin session_var
    binary=$(command -v kopia) || { echo 'Install kopia with Homebrew first.' >&2; return 1; }
    command -v op >/dev/null || { echo 'Install the 1Password CLI first.' >&2; return 1; }
    [[ -d "$HOME/Documents" ]] || { echo 'Documents directory is missing.' >&2; return 1; }
    export OP_BIOMETRIC_UNLOCK_ENABLED=false
    if ! op whoami </dev/null >/dev/null 2>&1; then
        signin=$(op signin) || { echo 'For first-time CLI setup, run op account add.' >&2; return 1; }
        eval "$signin"
    fi
    key=$(op read op://Homelab/backup_workstations/access_key_id)
    secret=$(op read op://Homelab/backup_workstations/secret_access_key)
    password=$(op read op://Homelab/backup_workstations/repository_password)
    # Keep the CLI session out of the privileged installer's environment.
    for session_var in "${!OP_SESSION@}"; do unset "$session_var"; done
    sudo -v
    printf '%s\0' "$key" "$secret" "$password" | sudo /bin/bash "$0" _enroll "$binary" "$HOME/Documents"
}

install_service() {
    local binary=$1 documents=$2 key secret password host stage old file
    [[ $EUID -eq 0 && -n ${SUDO_USER:-} && -d $documents ]] || return 1
    IFS= read -r -d '' key; IFS= read -r -d '' secret; IFS= read -r -d '' password
    [[ -n $key && -n $secret && -n $password ]] || { echo 'Empty 1Password field.' >&2; return 1; }
    host=$(hostname -s | tr '[:upper:]' '[:lower:]')
    install -d -o root -g wheel -m 700 "$runtime" "$runtime/cache"
    stage=$(mktemp -d "$runtime/enroll.XXXXXX")
    enroll_stage=$stage
    trap 'rm -rf -- "$enroll_stage"' EXIT
    export HOME=/var/root
    unset AWS_SESSION_TOKEN
    install -m 700 "$binary" "$stage/kopia"
    export AWS_ACCESS_KEY_ID="$key" AWS_SECRET_ACCESS_KEY="$secret" KOPIA_PASSWORD="$password"
    local -a cli=("$stage/kopia" --config-file="$stage/repository.config" --no-persist-credentials)
    "${cli[@]}" repository connect s3 --endpoint=backups.edgard.org:443 --region=us-east-1 \
        --bucket=backups --prefix=workstations/ --cache-directory="$runtime/cache" \
        --override-username=documents --override-hostname="$host"
    "${cli[@]}" policy set "$documents" --ignore-cache-dirs=true --ignore-dir-errors=false --ignore-file-errors=false \
        --add-ignore=.DS_Store --add-ignore=.Trash --add-ignore=.venv --add-ignore=node_modules \
        --add-ignore=__pycache__ '--add-ignore=*.tmp' '--add-ignore=*.temp'
    printf '%s' "$password" > "$stage/password"
    printf '%s' "$documents" > "$stage/source"
    install -m 700 "$0" "$stage/worker"
    touch "$logfile"
    chmod 600 "$logfile"
    cat > "$stage/job.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
    <key>Label</key><string>$label</string>
    <key>ProgramArguments</key><array><string>$runtime/worker</string><string>_snapshot</string></array>
    <key>StartCalendarInterval</key><dict><key>Hour</key><integer>3</integer><key>Minute</key><integer>0</integer></dict>
    <key>StandardOutPath</key><string>$logfile</string><key>StandardErrorPath</key><string>$logfile</string>
    <key>ProcessType</key><string>Background</string><key>LowPriorityIO</key><true/>
</dict></plist>
PLIST
    plutil -lint "$stage/job.plist" >/dev/null
    install -o root -g wheel -m 644 "$stage/job.plist" "$plist"
    for file in kopia worker; do mv -f "$stage/$file" "$runtime/$file"; done
    old=$(cat "$runtime/active" 2>/dev/null || true)
    printf '%s' "$stage" > "$stage/active.new"
    mv -f "$stage/active.new" "$runtime/active"
    trap - EXIT
    if ! launchctl print "system/$label" >/dev/null 2>&1; then launchctl bootstrap system "$plist"; fi
    # A running worker can still be opening its previous connection.
    if [[ $old == "$runtime"/enroll.* && $old != "$stage" ]] &&
        [[ $(launchctl print "system/$label") != *'state = running'* ]]; then
        rm -rf -- "$old"
    fi
    echo "Installed daily Kopia backup of $documents at 03:00."
}

case "${1:-}" in
    install) enroll ;;
    _enroll) install_service "$2" "$3" ;;
    _snapshot)
        [[ $EUID -eq 0 ]] || exit 1
        dir=$(cat "$runtime/active")
        KOPIA_PASSWORD=$(cat "$dir/password"); export KOPIA_PASSWORD
        exec "$runtime/kopia" --config-file="$dir/repository.config" snapshot create --fail-fast "$(cat "$dir/source")"
        ;;
    run) sudo launchctl kickstart "system/$label" ;;
    status)
        sudo launchctl print "system/$label"
        sudo tail -n 40 "$logfile"
        ;;
    uninstall)
        if [[ $EUID -ne 0 ]]; then exec sudo /bin/bash "$0" uninstall; fi
        if launchctl print "system/$label" >/dev/null 2>&1; then launchctl bootout "system/$label"; fi
        rm -f "$plist" "$logfile"
        rm -rf -- "$runtime"
        ;;
    *) echo "Usage: $0 {install|run|status|uninstall}" >&2; exit 2 ;;
esac
