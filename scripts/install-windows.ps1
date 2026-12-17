#Requires -RunAsAdministrator
<#
.SYNOPSIS
    blinda-claude, hardened install for Windows (and for WSL, which inherits it). Run it yourself, as administrator.

.DESCRIPTION
    1. Copies the hooks and your configuration to C:\Program Files\ClaudeCode\blinda-claude (UAC-protected).
    2. Writes C:\Program Files\ClaudeCode\managed-settings.d\50-blinda-claude.json: permissions, auto mode rules,
       hooks and wslInheritsWindowsSettings, so Claude Code in WSL uses the same protection.
    3. Creates an append-only action log in C:\ProgramData\ClaudeCode\blinda-claude\actions.jsonl.
    Claude Code cannot change any of it: only an administrator can.

    Run it from a copy you trust: an administrator runs this script and copies the hooks from the folder it is in.
    Install before letting Claude work on untrusted content, or check first that the copy has not changed.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File install-windows.ps1
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File install-windows.ps1 -Config D:\my\config.json
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File install-windows.ps1 -Uninstall
#>
param(
    [string]$Config = (Join-Path $env:APPDATA 'blinda-claude\config.json'),
    [string]$User = "$env:USERDOMAIN\$env:USERNAME",
    [switch]$Uninstall,
    [switch]$AllowUserWritablePython
)
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$system = 'C:\Program Files\ClaudeCode'
$target = Join-Path $system 'blinda-claude'
$dropins = Join-Path $system 'managed-settings.d'
$dropin = Join-Path $dropins '50-blinda-claude.json'
$logDir = 'C:\ProgramData\ClaudeCode\blinda-claude'
$log = Join-Path $logDir 'actions.jsonl'
$admins = '*S-1-5-32-544'
$systemSid = '*S-1-5-18'

if ($Uninstall) {
    Remove-Item $dropin -Force -ErrorAction SilentlyContinue
    Remove-Item $target -Recurse -Force -ErrorAction SilentlyContinue
    if (-not (Get-ChildItem $dropins -ErrorAction SilentlyContinue)) {
        Remove-Item $dropins -Force -ErrorAction SilentlyContinue
    }
    Write-Host "blinda-claude hardened install removed. The action log stays in $logDir."
    Write-Host 'Restart Claude Code on Windows and in WSL.'
    exit 0
}

$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python -or $python.Source -like '*WindowsApps*') {
    throw 'Python 3.10 or newer is needed (python.org for all users, or winget install Python.Python.3.13 --scope machine), not the Store alias.'
}

# The hooks run this exact interpreter (its absolute path goes into the managed settings). If a non-administrator
# can change it, its folder or its owner, they can switch the protection off: refuse, unless told otherwise.
$trusted = @('S-1-5-32-544', 'S-1-5-18', 'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464')
# Write data, append data, delete children, delete, change permissions, take ownership, generic write, generic all.
$writeRights = 0x2 -bor 0x4 -bor 0x40 -bor 0x10000 -bor 0x40000 -bor 0x80000 -bor 0x40000000 -bor 0x10000000
function Get-UntrustedWriters([string]$Path, [int]$Rights) {
    $acl = Get-Acl -LiteralPath $Path
    $writers = @()
    try { $owner = (New-Object Security.Principal.NTAccount $acl.Owner).Translate([Security.Principal.SecurityIdentifier]).Value }
    catch { $owner = $acl.Owner }
    if ($trusted -notcontains $owner) { $writers += "owner $($acl.Owner)" }
    foreach ($ace in $acl.Access) {
        if ($ace.AccessControlType -ne 'Allow' -or ($ace.PropagationFlags -band [Security.AccessControl.PropagationFlags]::InheritOnly)) { continue }
        try { $sid = $ace.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value } catch { $sid = "$($ace.IdentityReference)" }
        if ($trusted -notcontains $sid -and ([int64]$ace.FileSystemRights -band $Rights)) { $writers += "$($ace.IdentityReference)" }
    }
    return $writers
}
$pythonFolder = Split-Path -Parent $python.Source
$writers = @(Get-UntrustedWriters $python.Source $writeRights) + @(Get-UntrustedWriters $pythonFolder $writeRights) +
           @(Get-UntrustedWriters (Split-Path -Parent $pythonFolder) (0x40 -bor 0x40000 -bor 0x80000 -bor 0x10000000))
if ($writers) {
    $message = "Python ($($python.Source)) can be changed by non-administrators ($(($writers | Sort-Object -Unique) -join ', ')). " +
               'The hooks run it, so anything running as a user could switch the protection off. Install Python for all users ' +
               '(python.org installer: "Install for all users", in C:\Program Files) and run this script again.'
    if (-not $AllowUserWritablePython) { throw $message }
    Write-Warning "$message Continuing because of -AllowUserWritablePython."
}

# The sources are in folders that the user (and anything running as the user) can write: refuse links, so that a
# planted link cannot make the administrator copy another file into a readable place.
function Assert-PlainFile([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $item.Length -gt 1MB) {
        throw "Refusing ${Path}: not a plain file (link, folder or too large)."
    }
    $folder = $item.Directory
    while ($folder -and $folder.FullName.Length -gt $env:USERPROFILE.Length) {
        if ($folder.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Refusing ${Path}: the folder $($folder.FullName) is a link."
        }
        $folder = $folder.Parent
    }
}
if (-not (Get-Command bash -ErrorAction SilentlyContinue) -and -not (Test-Path 'C:\Program Files\Git\bin\bash.exe')) {
    Write-Warning 'Git for Windows (Git Bash) was not found: Claude Code needs it to run the hooks.'
}

function Invoke-Icacls {
    & icacls @args | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "icacls $($args -join ' ') failed." }
}

# Removes an item without ever following a link: a link is removed itself, never what it points to.
function Remove-WithoutFollowing([IO.FileSystemInfo]$Item) {
    if ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        if ($Item.PSIsContainer) { [IO.Directory]::Delete($Item.FullName, $false) } else { [IO.File]::Delete($Item.FullName) }
    } elseif ($Item.PSIsContainer) {
        foreach ($child in Get-ChildItem -LiteralPath $Item.FullName -Force) { Remove-WithoutFollowing $child }
        [IO.Directory]::Delete($Item.FullName, $false)
    } else {
        $Item.Attributes = [IO.FileAttributes]::Normal
        [IO.File]::Delete($Item.FullName)
    }
}

New-Item -ItemType Directory -Force -Path $target, $dropins | Out-Null

# 1. Leftovers: anything in the hooks folder that is not ours. The Program Files default permissions include
#    CREATOR OWNER (full control), so a folder created there by Claude Code running as administrator (a __pycache__
#    from Python, for example) stays writable by the user afterwards, and Python would load bytecode planted in it
#    instead of the protected .py files.
Get-ChildItem -LiteralPath $target -Force |
    Where-Object { $_.PSIsContainer -or ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
                   ($_.Name -notlike '*.py' -and $_.Name -ne 'config.json') } |
    ForEach-Object { Remove-WithoutFollowing $_ }

# 2. Owner and permissions. The owner can always change an item's permissions, so it must be the Administrators
#    group, not the user who ran the installer. Only administrators and SYSTEM may change anything; users may read
#    and run. No CREATOR OWNER, so nothing created later inside gives the user rights either.
$users = '*S-1-5-32-545'
Invoke-Icacls $system /setowner $admins
foreach ($folder in $target, $dropins) {
    Invoke-Icacls $folder /setowner $admins
    Invoke-Icacls $folder /inheritance:r /grant:r "${admins}:(OI)(CI)F" "${systemSid}:(OI)(CI)F" "${users}:(OI)(CI)RX"
}

foreach ($file in Get-ChildItem (Join-Path $root 'hooks') -Filter *.py -Force) {
    Assert-PlainFile $file.FullName
    [IO.File]::WriteAllBytes((Join-Path $target $file.Name), [IO.File]::ReadAllBytes($file.FullName))
}
$configArgs = @()
$installedConfig = Join-Path $target 'config.json'
Remove-Item $installedConfig -Force -ErrorAction SilentlyContinue
if (Test-Path -LiteralPath $Config) {
    Assert-PlainFile $Config
    $data = Get-Content -LiteralPath $Config -Raw -Encoding UTF8 | ConvertFrom-Json
    $json = $data | ConvertTo-Json -Depth 5
    [IO.File]::WriteAllText($installedConfig, $json + "`n", (New-Object Text.UTF8Encoding $false))
    $configArgs = @('--config', $installedConfig)
} else {
    Write-Host "No configuration at ${Config}: using the defaults (no trusted git owners, English)."
    Write-Host 'Run /blinda-claude:setup in Claude Code first to create one, or pass -Config FILE.'
}
& $python.Source -I -B (Join-Path $root 'scripts\build_managed.py') --platform windows @configArgs --out $dropin `
    --python $python.Source
if ($LASTEXITCODE -ne 0) { throw 'build_managed.py failed.' }

# 3. Every installed file: owned by Administrators, with the permissions of its folder (and nothing else).
foreach ($file in @(Get-ChildItem -LiteralPath $target -File -Force) + @(Get-Item -LiteralPath $dropin -Force)) {
    Invoke-Icacls $file.FullName /setowner $admins
    Invoke-Icacls $file.FullName /reset
}

# Append-only log: the user may only add data (AD), never change or delete it.
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
if (-not (Test-Path $log)) { New-Item -ItemType File -Path $log | Out-Null }
Invoke-Icacls $logDir /setowner $admins
Invoke-Icacls $logDir /inheritance:r /grant:r "${admins}:(OI)(CI)F" "${systemSid}:(OI)(CI)F" "${User}:(RX)"
Invoke-Icacls $log /setowner $admins
Invoke-Icacls $log /inheritance:r /grant:r "${admins}:F" "${systemSid}:F" "${User}:(RX,AD)"

Write-Host "Installed in $target and $dropin."
Write-Host "Action log: $log (append-only for $User)."
Write-Host 'WSL: for the log there too, run in WSL: sudo sh scripts/install-unix.sh --wsl-log'
Write-Host 'Restart Claude Code on Windows and in WSL, then check it with /status and /blinda-claude:setup.'
