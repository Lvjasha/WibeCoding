<#
.SYNOPSIS
    Удаление ScreenRecorder: ярлыки, автозапуск, запись в реестре, файлы.
.DESCRIPTION
    Скрипт копируется в папку установки, поэтому может запускаться и после
    перемещения исходного проекта. Записи и снимки НЕ удаляются, если явно не
    указан параметр -RemoveData.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File uninstall.ps1
    powershell -ExecutionPolicy Bypass -File uninstall.ps1 -RemoveData
#>
[CmdletBinding()]
param(
    [switch]$RemoveData,
    [string]$InstallDir = ''
)

$ErrorActionPreference = 'Stop'

$AppName = 'ScreenRecorder'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $InstallDir) { $InstallDir = Join-Path $env:LOCALAPPDATA 'Programs\ScreenRecorder' }

Write-Host "Удаление $AppName"

# --- Остановка процесса -------------------------------------------------------
Stop-Process -Name $AppName -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 400

# --- Реестр: автозапуск и «Установка и удаление программ» ---------------------
Remove-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' `
    -Name $AppName -ErrorAction SilentlyContinue
Write-Host '  автозапуск: выключен'

$reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\' + $AppName
if (Test-Path -LiteralPath $reg) {
    Remove-Item -LiteralPath $reg -Recurse -Force
    Write-Host '  запись в реестре: удалена'
}

# --- Ярлыки -------------------------------------------------------------------
$desktop = [Environment]::GetFolderPath('Desktop')
Remove-Item -LiteralPath (Join-Path $desktop ($AppName + '.lnk')) -Force -ErrorAction SilentlyContinue

$startMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\ScreenRecorder'
if (Test-Path -LiteralPath $startMenu) {
    Remove-Item -LiteralPath $startMenu -Recurse -Force
}
Write-Host '  ярлыки: удалены'

# --- Данные пользователя ------------------------------------------------------
$myDocs = [Environment]::GetFolderPath('MyDocuments')
$dataDir = Join-Path $myDocs $AppName
if ($RemoveData -and (Test-Path -LiteralPath $dataDir)) {
    Remove-Item -LiteralPath $dataDir -Recurse -Force
    Write-Host "  записи и снимки удалены: $dataDir"
} elseif (Test-Path -LiteralPath $dataDir) {
    Write-Host "  данные сохранены: $dataDir (добавьте -RemoveData, чтобы удалить)"
}

# --- Файлы программы ----------------------------------------------------------
# Скрипт может запускаться из удаляемой папки: копируем себя во временный
# каталог и продолжаем оттуда, иначе удаление папки не удастся.
$inInstall = $false
try {
    $normRoot = (Resolve-Path $Root).Path.TrimEnd('\')
    $normInst = (Resolve-Path $InstallDir).Path.TrimEnd('\')
    $inInstall = ($normRoot -ieq $normInst) -or $normRoot.StartsWith($normInst + '\', 'OrdinalIgnoreCase')
} catch {
    $inInstall = $true
}

if (Test-Path -LiteralPath $InstallDir) {
    if ($inInstall) {
        $tmp = Join-Path $env:TEMP ($AppName + '_uninstall.ps1')
        Copy-Item -LiteralPath $MyInvocation.MyCommand.Path -Destination $tmp -Force
        Write-Host "  продолжение из $tmp"
        $argLine = '-NoProfile -ExecutionPolicy Bypass -File "' + $tmp + '" -InstallDir "' + $InstallDir + '"'
        if ($RemoveData) { $argLine += ' -RemoveData' }
        Start-Process -FilePath 'powershell.exe' -ArgumentList $argLine -WindowStyle Hidden
        exit 0
    }
    Remove-Item -LiteralPath $InstallDir -Recurse -Force
    Write-Host "  папка удалена: $InstallDir"
}

Remove-Item -LiteralPath (Join-Path $env:TEMP ($AppName + '_uninstall.ps1')) -Force -ErrorAction SilentlyContinue

Write-Host ''
Write-Host "$AppName удалён."
