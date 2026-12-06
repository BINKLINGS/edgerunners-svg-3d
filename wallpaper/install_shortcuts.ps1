$ErrorActionPreference = "Stop"

$AppDir = Join-Path $PSScriptRoot "app"
$ExePath = Join-Path $AppDir "EdgerunnersWallpaper.exe"

if (-not (Test-Path $ExePath)) {
    throw "Cannot find $ExePath. Please build the wallpaper project first."
}

$StartMenuDir = [Environment]::GetFolderPath("Programs")
$WshShell = New-Object -ComObject WScript.Shell

$MainShortcutPath = Join-Path $StartMenuDir "赛博朋克边缘行者 动态壁纸.lnk"
$s1 = $WshShell.CreateShortcut($MainShortcutPath)
$s1.TargetPath = $ExePath
$s1.WorkingDirectory = $AppDir
$s1.IconLocation = "$ExePath,0"
$s1.Description = "启动并管理《赛博朋克：边缘行者》纯矢量景深动态壁纸"
$s1.Save()

$ToggleShortcutPath = Join-Path $StartMenuDir "赛博朋克边缘行者 动态壁纸（开关）.lnk"
$s2 = $WshShell.CreateShortcut($ToggleShortcutPath)
$s2.TargetPath = $ExePath
$s2.Arguments = "--toggle"
$s2.WorkingDirectory = $AppDir
$s2.IconLocation = "$ExePath,0"
$s2.Description = "一键开启或关闭《赛博朋克：边缘行者》动态壁纸"
$s2.Save()

$RunKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
Set-ItemProperty -Path $RunKey -Name "EdgerunnersSvgLiveWallpaper" -Value "`"$ExePath`""

Write-Host "Start Menu shortcuts created:"
Write-Host "  - $MainShortcutPath"
Write-Host "  - $ToggleShortcutPath"
Write-Host "Autostart registry set: $RunKey\EdgerunnersSvgLiveWallpaper"
