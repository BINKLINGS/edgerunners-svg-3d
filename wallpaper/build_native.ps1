$ErrorActionPreference = "Stop"
$WallpaperDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$NativeDir = Join-Path $WallpaperDir "native"
$OutDir = Join-Path $WallpaperDir "app"
$OutExe = Join-Path $OutDir "EdgerunnersWallpaper.exe"

# Stop running instance if present and wait for handle release
$procs = Get-Process -Name "EdgerunnersWallpaper" -ErrorAction SilentlyContinue
if ($procs) {
    $procs | Stop-Process -Force -ErrorAction SilentlyContinue
    $procs | Wait-Process -Timeout 5 -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 300
}
if (Test-Path $OutExe) {
    Remove-Item $OutExe -Force -ErrorAction SilentlyContinue
}

# Refresh compressed embedded assets & app.ico
python (Join-Path $WallpaperDir "build_wallpaper.py")
if ($LASTEXITCODE -ne 0) { throw "build_wallpaper.py failed" }

# Locate cached WebView2 native SDK
$WvPkg = Get-ChildItem (Join-Path $env:USERPROFILE ".nuget\packages\microsoft.web.webview2") -ErrorAction Stop |
    Sort-Object Name -Descending | Select-Object -First 1
$WvInc = Join-Path $WvPkg.FullName "build\native\include"
$WvLib = Join-Path $WvPkg.FullName "build\native\x64\WebView2LoaderStatic.lib"
if (-not (Test-Path $WvLib)) { throw "WebView2LoaderStatic.lib not found at $WvLib" }

# Locate VS vcvars64.bat
$Vcvars = @(
    "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat",
    "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat",
    "C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Vcvars) { throw "vcvars64.bat not found" }

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
Get-ChildItem $OutDir -File | Where-Object { $_.FullName -ne $OutExe } | Remove-Item -Force -ErrorAction SilentlyContinue

$ResFile = Join-Path $NativeDir "resource.res"
$RcFile = Join-Path $NativeDir "resource.rc"
$CppFile = Join-Path $NativeDir "main.cpp"
$ObjFile = Join-Path $NativeDir "main.obj"

$cmd = "`"$Vcvars`" >nul && cd /d `"$NativeDir`" && rc /nologo /fo `"$ResFile`" `"$RcFile`" && cl /nologo /O1 /Os /MT /EHsc /utf-8 /std:c++17 /GL /DNDEBUG /I`"$WvInc`" `"$CppFile`" `"$ResFile`" /Fo:`"$ObjFile`" /Fe:`"$OutExe`" /link /LTCG /SUBSYSTEM:WINDOWS `"$WvLib`" ole32.lib user32.lib gdi32.lib shell32.lib advapi32.lib version.lib shlwapi.lib wtsapi32.lib"
cmd /c $cmd
if ($LASTEXITCODE -ne 0) { throw "Native C++ build failed" }

Remove-Item $ObjFile, $ResFile -Force -ErrorAction SilentlyContinue

$info = Get-Item $OutExe
Write-Host ("Built single-file native EXE: {0} ({1:N0} bytes / {2:N2} MB)" -f $info.FullName, $info.Length, ($info.Length / 1MB))
