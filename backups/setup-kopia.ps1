#Requires -RunAsAdministrator
param(
    [Parameter(Mandatory, Position = 0)]
    [ValidateSet('install', 'uninstall', 'run', 'status', '_snapshot')]
    [string]$Action
)

$ErrorActionPreference = 'Stop'
# Use the same native directory when enrollment starts in 32-bit PowerShell.
$machinePrograms = if ($env:ProgramW6432) { $env:ProgramW6432 } else { $env:ProgramFiles }
$Runtime = Join-Path $machinePrograms 'Kopia Documents Backup'
$Worker = Join-Path $Runtime 'worker.ps1'
$Log = Join-Path $Runtime 'backup.log'
$TaskName = 'KopiaDocumentsBackup'

function Protect-Directory([string]$Path) {
    $acl = Get-Acl -LiteralPath $Path
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($rule in @($acl.Access)) { $acl.RemoveAccessRuleSpecific($rule) }
    foreach ($sid in 'S-1-5-18', 'S-1-5-32-544') {
        $identity = [Security.Principal.SecurityIdentifier]::new($sid)
        $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
            $identity, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow'))
    }
    Set-Acl -LiteralPath $Path -AclObject $acl
}

function Read-BackupField([string]$Field) {
    $value = & op.exe read "op://Homelab/backup_workstations/$Field"
    if ($LASTEXITCODE -ne 0 -or -not $value) { throw "Could not read $Field from 1Password." }
    return ($value -join "`n")
}

function Remove-PreviousDocumentsTask {
    $oldTask = Get-ScheduledTask -TaskPath '\' -TaskName 'ResticBackup' -ErrorAction SilentlyContinue
    if (-not $oldTask) { return }
    $oldRuntime = Join-Path $env:ProgramData 'restic-backup'
    $oldWorker = Join-Path $oldRuntime 'restic-backup.ps1'
    $expectedArgs = "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$oldWorker`""
    $actions = @($oldTask.Actions)
    if ($actions.Count -ne 1 -or (Split-Path $actions[0].Execute -Leaf) -ne 'powershell.exe' -or
        $actions[0].Arguments -ne $expectedArgs) {
        Write-Warning 'An unrelated task named ResticBackup was left in place.'
        return
    }
    if ($oldTask.State -eq 'Running') { Stop-ScheduledTask -InputObject $oldTask }
    if (Test-Path -LiteralPath $oldRuntime) {
        $item = Get-Item -LiteralPath $oldRuntime -Force
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            Write-Warning "Leaving redirected legacy directory at $oldRuntime."
        } else {
            Remove-Item -LiteralPath $oldRuntime -Recurse -Force
        }
    }
    Unregister-ScheduledTask -InputObject $oldTask -Confirm:$false
}

function Install-Backup {
    $source = Join-Path ([Environment]::GetFolderPath('UserProfile')) 'Documents'
    if (-not (Test-Path -LiteralPath $source -PathType Container)) { throw "Missing Documents folder: $source" }
    $kopia = (Get-Command kopia.exe -CommandType Application).Source
    $hostName = $env:COMPUTERNAME.ToLowerInvariant()
    $key = Read-BackupField 'access_key_id'
    $secret = Read-BackupField 'secret_access_key'
    $password = Read-BackupField 'repository_password'
    New-Item -ItemType Directory -Force -Path $Runtime | Out-Null
    Protect-Directory $Runtime
    $stage = Join-Path $Runtime ([guid]::NewGuid().ToString())
    $cache = Join-Path $Runtime 'cache'
    New-Item -ItemType Directory -Force -Path $stage, $cache | Out-Null
    $published = $false
    $saved = @{}
    foreach ($name in 'KOPIA_PASSWORD', 'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_SESSION_TOKEN') {
        $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
    }
    try {
        $env:KOPIA_PASSWORD = $password
        $env:AWS_ACCESS_KEY_ID = $key
        $env:AWS_SECRET_ACCESS_KEY = $secret
        Remove-Item Env:AWS_SESSION_TOKEN -ErrorAction SilentlyContinue
        $config = Join-Path $stage 'repository.config'
        $options = @("--config-file=$config", '--no-persist-credentials')
        & $kopia @options repository connect s3 --endpoint=backups.edgard.org:443 --region=us-east-1 --bucket=backups --prefix=workstations/ "--cache-directory=$cache" --override-username=documents "--override-hostname=$hostName"
        if ($LASTEXITCODE -ne 0) { throw 'Kopia repository connection failed.' }
        $excludes = '$RECYCLE.BIN', 'System Volume Information', '.venv', 'node_modules', '__pycache__', '*.tmp', '*.temp', 'Thumbs.db', 'desktop.ini'
        $rules = @($excludes | ForEach-Object { "--add-ignore=$_" })
        & $kopia @options policy set $source --ignore-cache-dirs=true --ignore-dir-errors=false --ignore-file-errors=false @rules
        if ($LASTEXITCODE -ne 0) { throw 'Kopia source policy could not be saved.' }
        [IO.File]::WriteAllText((Join-Path $stage 'source'), $source)
        # Machine scope permits SYSTEM to decrypt after logoff. The directory ACL
        # restricts the ciphertext and Kopia's S3 connection to SYSTEM and admins.
        Add-Type -AssemblyName System.Security
        $cipher = [Security.Cryptography.ProtectedData]::Protect([Text.Encoding]::UTF8.GetBytes($password), $null, 'LocalMachine')
        [IO.File]::WriteAllBytes((Join-Path $stage 'password'), $cipher)
        [IO.File]::Copy($kopia, (Join-Path $stage 'kopia.exe'))
        $newWorker = Join-Path $stage 'worker.ps1'
        Copy-Item -LiteralPath $PSCommandPath -Destination $newWorker
        Move-Item -LiteralPath $newWorker -Destination $Worker -Force
        $active = Join-Path $Runtime 'active'
        $previous = if ([IO.File]::Exists($active)) { [IO.File]::ReadAllText($active) }
        [IO.File]::WriteAllText("$stage.active", (Split-Path $stage -Leaf))
        if ([IO.File]::Exists($active)) {
            [IO.File]::Replace("$stage.active", $active, [System.Management.Automation.Language.NullString]::Value)
        } else { [IO.File]::Move("$stage.active", $active) }
        $published = $true
        $shell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
        $job = New-ScheduledTaskAction -Execute $shell -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$Worker`" _snapshot"
        $trigger = New-ScheduledTaskTrigger -Daily -At 3:00AM
        $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -DontStopOnIdleEnd -MultipleInstances IgnoreNew -Priority 7
        $principal = New-ScheduledTaskPrincipal -UserId 'S-1-5-18' -LogonType ServiceAccount -RunLevel Highest
        Register-ScheduledTask -TaskName $TaskName -Action $job -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
        # A concurrent worker may still be reading its old configuration.
        if ($previous -match '^[a-f0-9-]{36}$' -and (Get-ScheduledTask -TaskName $TaskName).State -ne 'Running') {
            $oldDir = Join-Path $Runtime $previous
            if (Test-Path -LiteralPath $oldDir) { Remove-Item -LiteralPath $oldDir -Recurse -Force }
        }
        Start-ScheduledTask -TaskPath '\' -TaskName $TaskName
        Remove-PreviousDocumentsTask
        Write-Host "Started the first Kopia backup of $source and scheduled it daily at 03:00."
    } finally {
        foreach ($name in $saved.Keys) { [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process') }
        if (-not $published) { Remove-Item -LiteralPath $stage -Recurse -Force }
    }
}

switch ($Action) {
    'install' { Install-Backup }
    '_snapshot' {
        $dir = Join-Path $Runtime ([IO.File]::ReadAllText((Join-Path $Runtime 'active')))
        $source = [IO.File]::ReadAllText((Join-Path $dir 'source'))
        $config = Join-Path $dir 'repository.config'
        Add-Type -AssemblyName System.Security
        $cipher = [IO.File]::ReadAllBytes((Join-Path $dir 'password'))
        $env:KOPIA_PASSWORD = [Text.Encoding]::UTF8.GetString([Security.Cryptography.ProtectedData]::Unprotect($cipher, $null, 'LocalMachine'))
        $binary = Join-Path $dir 'kopia.exe'
        $ErrorActionPreference = 'Continue' # Native stderr is normal Kopia progress in Windows PowerShell.
        "$(Get-Date -Format o) Starting Kopia snapshot" | Out-File -LiteralPath $Log -Append -ErrorAction Stop
        & $binary "--config-file=$config" snapshot create --fail-fast $source 2>&1 | Out-File -LiteralPath $Log -Append -ErrorAction Stop
        $code = $LASTEXITCODE
        "$(Get-Date -Format o) Kopia exited with $code" | Out-File -LiteralPath $Log -Append -ErrorAction Stop
        exit $code
    }
    'run' { Start-ScheduledTask -TaskName $TaskName }
    'status' {
        Get-ScheduledTask -TaskName $TaskName | Format-List TaskName, State
        Get-ScheduledTaskInfo -TaskName $TaskName | Format-List LastRunTime, LastTaskResult, NextRunTime
        if (Test-Path -LiteralPath $Log) { Get-Content -LiteralPath $Log -Tail 40 }
    }
    'uninstall' {
        if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
            Stop-ScheduledTask -TaskName $TaskName
            Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        }
        if (Test-Path -LiteralPath $Runtime) { Remove-Item -LiteralPath $Runtime -Recurse -Force }
    }
}
