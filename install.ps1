# Installs dist\HumanType.exe for the current user (no admin needed):
#   %LOCALAPPDATA%\Programs\HumanType\HumanType.exe
#   + Start menu shortcut, + desktop shortcut
# Uninstall: delete that folder and the two shortcuts.
$ErrorActionPreference = 'Stop'
$src = Join-Path $PSScriptRoot 'dist\HumanType.exe'
if (-not (Test-Path $src)) { throw "Build first: run build.bat" }

$dir = Join-Path $env:LOCALAPPDATA 'Programs\HumanType'
New-Item -ItemType Directory -Force $dir | Out-Null
Get-Process HumanType -ErrorAction SilentlyContinue | Stop-Process -Force
Copy-Item $src (Join-Path $dir 'HumanType.exe') -Force
$exe = Join-Path $dir 'HumanType.exe'

$shell = New-Object -ComObject WScript.Shell
foreach ($folder in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
    $lnk = $shell.CreateShortcut((Join-Path $folder 'HumanType.lnk'))
    $lnk.TargetPath = $exe
    $lnk.WorkingDirectory = $dir
    $lnk.IconLocation = "$exe,0"
    $lnk.Description = 'Types pasted text like a person (Ctrl+Alt+B)'
    $lnk.Save()
}
Write-Output "Installed to $exe"
