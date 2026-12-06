$ErrorActionPreference = "SilentlyContinue"

$StartMenuDir = [Environment]::GetFolderPath("Programs")
Remove-Item (Join-Path $StartMenuDir "赛博朋克边缘行者 动态壁纸.lnk") -Force
Remove-Item (Join-Path $StartMenuDir "赛博朋克边缘行者 动态壁纸（开关）.lnk") -Force

$RunKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
Remove-ItemProperty -Path $RunKey -Name "EdgerunnersSvgLiveWallpaper"

Write-Host "Removed Start Menu shortcuts and autostart registry entry."
