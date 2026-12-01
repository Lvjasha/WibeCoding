<#
.SYNOPSIS
    Установка ScreenRecorder: копирование программы, ярлыки и запись в
    «Приложения и другие программы» для удаления из Панели управления.
.DESCRIPTION
    Установка идёт в профиль пользователя (%LOCALAPPDATA%), поэтому права
    администратора не требуются.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File install.ps1
    powershell -ExecutionPolicy Bypass -File install.ps1 -Autostart
#>
[CmdletBinding()]
param(
    [string]$InstallDir = '',
    [string]$SourceDir = '',
    [switch]$Autostart,
    [switch]$NoShortcut
)

$ErrorActionPreference = 'Stop'

$AppName = 'ScreenRecorder'
$AppVersion = '1.0.0'
$Publisher = 'WibeCoding'

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $SourceDir) { $SourceDir = Join-Path $Root 'dist\ScreenRecorder' }
if (-not $InstallDir) { $InstallDir = Join-Path $env:LOCALAPPDATA 'Programs\ScreenRecorder' }

$ExeSource = Join-Path $SourceDir 'ScreenRecorder.exe'
if (-not (Test-Path -LiteralPath $ExeSource)) {
    throw "Не найден $ExeSource. Сначала соберите программу: .venv\Scripts\python.exe build.py"
}

Write-Host "Установка $AppName v$AppVersion"
Write-Host "  Источник  : $SourceDir"
Write-Host "  Назначение: $InstallDir"

# --- Остановка работающей версии и копирование --------------------------------
Stop-Process -Name $AppName -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 400
if (Test-Path -LiteralPath $InstallDir) {
    Remove-Item -LiteralPath $InstallDir -Recurse -Force
}
New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
Copy-Item -Path (Join-Path $SourceDir '*') -Destination $InstallDir -Recurse -Force

$Exe = Join-Path $InstallDir 'ScreenRecorder.exe'
if (-not (Test-Path -LiteralPath $Exe)) { throw "Копирование не удалось: нет $Exe" }

if (Test-Path -LiteralPath (Join-Path $Root 'uninstall.ps1')) {
    Copy-Item -LiteralPath (Join-Path $Root 'uninstall.ps1') -Destination $InstallDir -Force
}
$UninstallPs1 = Join-Path $InstallDir 'uninstall.ps1'

# --- Ярлыки -------------------------------------------------------------------
$shell = New-Object -ComObject WScript.Shell

if (-not $NoShortcut) {
    $desktop = [Environment]::GetFolderPath('Desktop')
    $lnk = $shell.CreateShortcut((Join-Path $desktop ($AppName + '.lnk')))
    $lnk.TargetPath = $Exe
    $lnk.WorkingDirectory = $InstallDir
    $lnk.IconLocation = $Exe + ',0'
    $lnk.Description = 'Запись экрана и звука'
    $lnk.Save()
    Write-Host '  ярлык: Рабочий стол'

    $folder = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\ScreenRecorder'
    New-Item -ItemType Directory -Path $folder -Force | Out-Null

    $lnk2 = $shell.CreateShortcut((Join-Path $folder ($AppName + '.lnk')))
    $lnk2.TargetPath = $Exe
    $lnk2.WorkingDirectory = $InstallDir
    $lnk2.IconLocation = $Exe + ',0'
    $lnk2.Description = 'Запись экрана и звука'
    $lnk2.Save()
    Write-Host '  ярлык: Меню Пуск'

    $un = $shell.CreateShortcut((Join-Path $folder 'Удалить ScreenRecorder.lnk'))
    $un.TargetPath = 'powershell.exe'
    $un.Arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + $UninstallPs1 + '"'
    $un.IconLocation = 'shell32.dll,131'
    $un.Description = 'Удалить программу'
    $un.Save()
}

# --- Автозапуск ---------------------------------------------------------------
$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
if ($Autostart) {
    Set-ItemProperty -Path $runKey -Name $AppName -Value ('"' + $Exe + '" --minimized')
    Write-Host '  автозапуск: включён'
} else {
    Remove-ItemProperty -Path $runKey -Name $AppName -ErrorAction SilentlyContinue
}

# --- Запись для «Установки и удаления программ» -------------------------------
$bytes = 0
Get-ChildItem -LiteralPath $InstallDir -Recurse -File | ForEach-Object { $bytes += $_.Length }
$sizeKb = [int]($bytes / 1024)

$reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\' + $AppName
New-Item -Path $reg -Force | Out-Null
Set-ItemProperty -Path $reg -Name DisplayName -Value $AppName
Set-ItemProperty -Path $reg -Name DisplayVersion -Value $AppVersion
Set-ItemProperty -Path $reg -Name Publisher -Value $Publisher
Set-ItemProperty -Path $reg -Name InstallLocation -Value $InstallDir
Set-ItemProperty -Path $reg -Name DisplayIcon -Value $Exe
Set-ItemProperty -Path $reg -Name EstimatedSize -Value $sizeKb
Set-ItemProperty -Path $reg -Name NoRepair -Value 1 -Type DWord
Set-ItemProperty -Path $reg -Name NoModify -Value 1 -Type DWord
Set-ItemProperty -Path $reg -Name UninstallString -Value ('powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + $UninstallPs1 + '"')
Write-Host '  запись в реестре: создана'

$myDocs = [Environment]::GetFolderPath('MyDocuments')
Write-Host ''
Write-Host "Готово. Запуск: $Exe"
Write-Host "Папка записей и снимков: $myDocs\$AppName"
Write-Host 'Удаление: Панель управления -> Программы -> ScreenRecorder, или uninstall.ps1'
