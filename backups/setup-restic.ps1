#Requires -RunAsAdministrator

# Run from Windows PowerShell as Administrator. The scheduled task backs up the
# installing user's Documents at 03:00 under the SYSTEM account.
param(
    [Parameter(Mandatory, Position = 0)]
    [ValidateSet('install', 'uninstall', 'run', 'status')]
    [string]$Action
)

$ErrorActionPreference = 'Stop'
$ConfigDir = Join-Path $env:ProgramData 'restic-backup'
$PasswordFile = Join-Path $ConfigDir 'password'
$BackupScript = Join-Path $ConfigDir 'restic-backup.ps1'
$LogFile = Join-Path $ConfigDir 'restic-backup.log'
$TaskName = 'ResticBackup'

function Set-ResticRuntimeAcl {
    param([string]$Path, [switch]$Directory)

    $acl = Get-Acl -LiteralPath $Path
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($rule in @($acl.Access)) {
        $acl.RemoveAccessRuleSpecific($rule)
    }
    $inheritance = if ($Directory) { 'ContainerInherit,ObjectInherit' } else { 'None' }
    # SYSTEM and BUILTIN\Administrators, including on non-English installations.
    foreach ($sid in 'S-1-5-18', 'S-1-5-32-544') {
        $identity = [System.Security.Principal.SecurityIdentifier]::new($sid)
        $rule = [System.Security.AccessControl.FileSystemAccessRule]::new(
            $identity, 'FullControl', $inheritance, 'None', 'Allow'
        )
        $acl.AddAccessRule($rule)
    }
    Set-Acl -LiteralPath $Path -AclObject $acl
}

function Install-ResticBackup {
    $restic = Get-Command restic -CommandType Application -ErrorAction SilentlyContinue
    if (-not $restic) { throw 'Install restic first with winget install restic.restic.' }
    $resticBin = $restic.Source
    $resticHost = $env:COMPUTERNAME.ToLowerInvariant()
    $backupPath = Join-Path ([Environment]::GetFolderPath('UserProfile')) 'Documents'

    New-Item -Path $ConfigDir -ItemType Directory -Force | Out-Null
    Set-ResticRuntimeAcl $ConfigDir -Directory
    $cacheDir = Join-Path $ConfigDir 'cache'
    New-Item -Path $cacheDir -ItemType Directory -Force | Out-Null
    Set-ResticRuntimeAcl $cacheDir -Directory
    if (-not (Test-Path -LiteralPath $LogFile)) {
        New-Item -Path $LogFile -ItemType File | Out-Null
    }
    Set-ResticRuntimeAcl $LogFile

    if (-not (Test-Path -LiteralPath $PasswordFile)) {
        $secret = Read-Host 'Enter restic repository password' -AsSecureString
        $password = [System.Net.NetworkCredential]::new('', $secret).Password
        if (-not $password) { throw 'Password cannot be empty.' }
        $password | Set-Content -LiteralPath $PasswordFile -NoNewline
    }
    Set-ResticRuntimeAcl $PasswordFile

    $excludeFile = Join-Path $ConfigDir 'excludes.txt'
    @'
$RECYCLE.BIN
System Volume Information
.venv
node_modules
__pycache__
*.tmp
*.temp
Thumbs.db
desktop.ini
'@ | Set-Content -LiteralPath $excludeFile -Encoding UTF8
    Set-ResticRuntimeAcl $excludeFile

    # Single-quoted PowerShell literals preserve spaces, apostrophes and dollar
    # signs in paths. The rest of the worker is written verbatim.
    $workerSettings = @(
        '$ResticBin = ''{0}''' -f $resticBin.Replace("'", "''")
        '$ResticHost = ''{0}''' -f $resticHost.Replace("'", "''")
        '$BackupPath = ''{0}''' -f $backupPath.Replace("'", "''")
    )
    $worker = @'
$ErrorActionPreference = 'Stop'
$LogFile = Join-Path $PSScriptRoot 'restic-backup.log'
$env:USERPROFILE = "$env:SystemRoot\System32\Config\SystemProfile"
$env:RESTIC_CACHE_DIR = Join-Path $PSScriptRoot 'cache'
$env:RESTIC_PASSWORD_FILE = Join-Path $PSScriptRoot 'password'
$env:RESTIC_REST_USERNAME = 'restic'
$env:RESTIC_REST_PASSWORD = (Get-Content -LiteralPath $env:RESTIC_PASSWORD_FILE -Raw).Trim()
$env:RESTIC_REPOSITORY = 'rest:http://restic.edgard.org:8000/'

if ($args[0] -eq 'snapshots') {
    & $ResticBin --retry-lock 30m snapshots --host $ResticHost --path $BackupPath --json
    exit $LASTEXITCODE
}

function Write-BackupLog([string]$Message) {
    "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') - $Message" | Out-File -LiteralPath $LogFile -Append
}

Write-BackupLog 'Starting backup...'
$backupArgs = @(
    '--retry-lock', '30m', 'backup', '--host', $ResticHost, '--tag', 'documents',
    '--exclude-file', (Join-Path $PSScriptRoot 'excludes.txt'), '--exclude-caches', '--verbose', $BackupPath
)
# Windows PowerShell turns redirected native stderr into error records. Log
# both streams and use restic's exit code to report the backup result.
$ErrorActionPreference = 'Continue'
& $ResticBin @backupArgs 2>&1 | Out-File -LiteralPath $LogFile -Append -ErrorAction Stop
$result = $LASTEXITCODE
if ($result -ne 0) {
    Write-BackupLog "Backup failed with exit code $result"
    exit $result
}
Write-BackupLog 'Backup complete.'
'@
    $workerSettings + $worker | Set-Content -LiteralPath "$BackupScript.new" -Encoding UTF8
    Set-ResticRuntimeAcl "$BackupScript.new"
    Move-Item -LiteralPath "$BackupScript.new" -Destination $BackupScript -Force

    $taskAction = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$BackupScript`""
    $trigger = New-ScheduledTaskTrigger -Daily -At 3:00AM
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -DontStopOnIdleEnd -Priority 7
    $principal = New-ScheduledTaskPrincipal -UserId 'NT AUTHORITY\SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    Register-ScheduledTask -TaskName $TaskName -Action $taskAction -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null

    $snapshots = $null
    if (Test-Path -LiteralPath $backupPath -PathType Container) {
        $json = & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $BackupScript snapshots
        if ($LASTEXITCODE -eq 0) {
            $snapshots = $json | ConvertFrom-Json -ErrorAction SilentlyContinue
        }
    }
    if ($snapshots) {
        Write-Host "Snapshots already exist for $backupPath. Skipping initial backup."
    } else {
        Start-ScheduledTask -TaskName $TaskName
        Write-Host "Initial backup started. See $LogFile for progress."
    }
    Write-Host "Installed daily backup of $backupPath at 03:00."
}

switch ($Action) {
    'install' { Install-ResticBackup }
    'uninstall' {
        if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        }
        if (Test-Path -LiteralPath $ConfigDir) {
            Remove-Item -LiteralPath $ConfigDir -Recurse -Force
        }
        Write-Host 'Removed the local restic backup installation.'
    }
    'run' {
        if (-not (Test-Path -LiteralPath $BackupScript)) { throw 'Run install first.' }
        & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $BackupScript
        exit $LASTEXITCODE
    }
    'status' {
        $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        if ($task) {
            $task | Format-List -Property @('TaskName', 'State')
            $task | Get-ScheduledTaskInfo | Format-List -Property @('LastRunTime', 'LastTaskResult', 'NextRunTime')
        } else {
            Write-Host "Scheduled task '$TaskName' is not installed."
        }
        if (Test-Path -LiteralPath $LogFile) {
            Get-Content -LiteralPath $LogFile -Tail 50
        }
    }
}
