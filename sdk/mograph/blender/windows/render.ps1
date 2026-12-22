# VE corner-column renderer. Keep this file pure ASCII with CRLF line endings.
param(
    [ValidateSet('', 'turbo', 'fast', 'final', 'preview', 'smoke')][string]$Mode = '',
    [string]$Frames = '',
    [switch]$NoOpen
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Root = $PSScriptRoot
$Log = Join-Path $Root 'render.log'
$Out = Join-Path $Root 'output'
$Runtime = Join-Path $Root '_runtime'
$Version = '4.5.18'
$ZipName = "blender-$Version-windows-x64.zip"
$Url = "https://download.blender.org/release/Blender4.5/$ZipName"
$Sha256 = 'a30713554b8fe83e92114d7792a75cbc5204333b6edd886852c82195572a6c34'

function Say([string]$Text) {
    Write-Host $Text
    try { Add-Content -LiteralPath $Log -Value $Text -Encoding UTF8 } catch { }
}

function Test-Blender([string]$Exe) {
    if (-not $Exe -or -not (Test-Path -LiteralPath $Exe -PathType Leaf)) { return $false }
    try { $text = (& $Exe --version 2>$null | Out-String) } catch { return $false }
    if ($text -notmatch 'Blender (\d+)\.(\d+)') { return $false }
    # the pipeline uses the 4.2 - 4.5 API
    return ([int]$Matches[1] -eq 4 -and [int]$Matches[2] -ge 2)
}

function Get-Candidates {
    if ($env:VE_BLENDER) { $env:VE_BLENDER }
    Get-ChildItem -Path (Join-Path $Runtime 'blender') -Filter blender.exe -Recurse -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }
    $cmd = Get-Command blender -ErrorAction SilentlyContinue
    if ($cmd) { $cmd.Source }
    $keys = @()
    foreach ($hive in 'HKLM:', 'HKCU:') {
        $keys += "$hive\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*"
        $keys += "$hive\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*"
    }
    Get-ItemProperty -Path $keys -ErrorAction SilentlyContinue |
        Where-Object { $_.DisplayName -like 'Blender*' -and $_.InstallLocation } |
        ForEach-Object { Join-Path $_.InstallLocation 'blender.exe' }
    foreach ($hive in 'HKLM:', 'HKCU:') {
        $app = Get-ItemProperty -Path "$hive\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\blender.exe" -ErrorAction SilentlyContinue
        if ($app) { $app.'(default)' }
        Get-ChildItem -Path "$hive\SOFTWARE\BlenderFoundation" -ErrorAction SilentlyContinue | ForEach-Object {
            $p = Get-ItemProperty -Path $_.PSPath -ErrorAction SilentlyContinue
            if ($p.Install_Dir) { Join-Path $p.Install_Dir 'blender.exe' }
        }
    }
    $folders = @()
    foreach ($pf in $env:ProgramFiles, ${env:ProgramFiles(x86)}) {
        if ($pf) {
            $folders += Join-Path $pf 'Blender Foundation\Blender *'
            $folders += Join-Path $pf 'Steam\steamapps\common\Blender'
        }
    }
    $steam = Get-ItemProperty -Path 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue
    if ($steam.SteamPath) {
        $vdf = Join-Path $steam.SteamPath 'steamapps\libraryfolders.vdf'
        $folders += Join-Path $steam.SteamPath 'steamapps\common\Blender'
        if (Test-Path -LiteralPath $vdf) {
            Select-String -LiteralPath $vdf -Pattern '"path"\s+"([^"]+)"' | ForEach-Object {
                $folders += Join-Path ($_.Matches[0].Groups[1].Value -replace '\\\\', '\') 'steamapps\common\Blender'
            }
        }
    }
    foreach ($base in $env:USERPROFILE, $env:ProgramData) {
        if ($base) { $folders += Join-Path $base 'scoop\apps\blender*\current' }
    }
    if ($env:ProgramData) { $folders += Join-Path $env:ProgramData 'chocolatey\lib\blender*\tools\blender*' }
    foreach ($f in $folders) {
        Get-ChildItem -Path (Join-Path $f 'blender.exe') -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | ForEach-Object { $_.FullName }
    }
}

function Find-Blender {
    foreach ($c in @(Get-Candidates)) { if (Test-Blender $c) { return $c } }
    return $null
}

function Install-Blender {
    New-Item -ItemType Directory -Force -Path $Runtime | Out-Null
    $zip = Join-Path $Runtime $ZipName
    try {
        if (-not (Test-Path -LiteralPath $zip) -or (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $Sha256) {
            Say "Downloading portable Blender $Version (about 400 MB, one time only)..."
            if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
                & curl.exe -L --fail --retry 5 -o $zip $Url
                if ($LASTEXITCODE -ne 0) { throw "download failed (curl exit $LASTEXITCODE)" }
            } else {
                [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
                Invoke-WebRequest -Uri $Url -OutFile $zip -UseBasicParsing
            }
        }
        if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $Sha256) {
            Remove-Item -LiteralPath $zip -Force
            throw 'the downloaded file is corrupted (SHA256 mismatch); run again'
        }
        Say 'Extracting Blender...'
        $dest = Join-Path $Runtime 'blender'
        New-Item -ItemType Directory -Force -Path $dest | Out-Null
        Expand-Archive -LiteralPath $zip -DestinationPath $dest -Force
    } catch {
        Say "Portable download failed: $($_.Exception.Message)"
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw }
        Say 'Trying winget...'
        & winget install --id BlenderFoundation.Blender.LTS.4.5 -e --silent --accept-package-agreements --accept-source-agreements
    }
}

function Select-Mode {
    $gpu = ''
    try { $gpu = (Get-CimInstance Win32_VideoController -ErrorAction Stop | ForEach-Object { $_.Name }) -join '; ' } catch { }
    Say "Graphics: $gpu"
    $default = 'turbo'
    if ($gpu -match 'NVIDIA|Radeon RX|Radeon Pro|Intel\(R\) Arc') { $default = 'fast' }
    $map = @{ '1' = 'fast'; '2' = 'final'; '3' = 'turbo' }
    Write-Host ''
    Write-Host '  1) Fast   720p  (Cycles, needs a good GPU)'
    Write-Host '  2) Final  1080p (Cycles, best quality, slowest)'
    Write-Host '  3) Turbo  720p  (EEVEE, much faster)'
    Write-Host "Press 1, 2 or 3. Starting '$default' automatically in 10 seconds..."
    try {
        $until = (Get-Date).AddSeconds(10)
        while ((Get-Date) -lt $until) {
            if ([Console]::KeyAvailable) {
                $k = [string][Console]::ReadKey($true).KeyChar
                if ($map.ContainsKey($k)) { return $map[$k] }
                break
            }
            Start-Sleep -Milliseconds 100
        }
    } catch { }
    return $default
}

function Invoke-Render([string]$Exe, [string]$RenderMode) {
    $a = @('-b', '--factory-startup', '--python-exit-code', '1',
           '-P', (Join-Path $Root 'mograph/blender/pipeline.py'), '--',
           '--project', (Join-Path $Root 'project'), '--out', $Out, '--mode', $RenderMode)
    if ($Frames) { $a += @('--frames', $Frames) }
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'   # Blender writes warnings to stderr
    try {
        & $Exe @a 2>&1 | ForEach-Object {
            $line = "$_"
            Add-Content -LiteralPath $Log -Value $line -Encoding UTF8
            if ($line -match '^\[VE\]|Error|Traceback') { Write-Host $line }
        }
        return $LASTEXITCODE
    } finally { $ErrorActionPreference = $old }
}

$code = 1
try {
    Set-Content -LiteralPath $Log -Value "VE render log $(Get-Date -Format s)" -Encoding UTF8
    New-Item -ItemType Directory -Force -Path $Out | Out-Null

    $assets = Join-Path $Root 'project/assets'
    $narration = Join-Path $assets 'narration.mp3'
    $mine = Get-ChildItem -LiteralPath $Root -Filter *.mp3 -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($mine) { Copy-Item -LiteralPath $mine.FullName -Destination $narration -Force; Say "Narration: $($mine.Name)" }
    elseif (-not (Test-Path -LiteralPath $narration)) {
        Say 'WARNING: no narration MP3 found. The video will be SILENT.'
        Say '         Put your MP3 next to run_render.bat and run again (rendered frames are reused).'
    }

    if (-not $Mode) { $Mode = Select-Mode }
    $blender = Find-Blender
    if (-not $blender) { Install-Blender; $blender = Find-Blender }
    if (-not $blender) { throw 'Blender 4.2 - 4.5 could not be found or installed' }
    Say "Blender: $blender"
    Say "Mode: $Mode. Rendering can take a long time; closing the window is safe, the next run resumes."

    $code = Invoke-Render $blender $Mode
    if ($code -ne 0) {
        Say "Render failed (exit $code). Retrying with safe settings (Cycles on CPU, slow)..."
        $env:VE_FORCE_CPU = '1'
        if ($Mode -eq 'turbo') { $Mode = 'fast' }
        $code = Invoke-Render $blender $Mode
    }
    if ($code -ne 0) { throw "Blender exited with code $code" }
    if (-not (Test-Path -LiteralPath (Join-Path $Out 'corner_column_final.mp4'))) { throw 'the MP4 was not produced' }
    Say "DONE. Output folder: $Out"
    if (-not $NoOpen) { try { Invoke-Item -LiteralPath $Out } catch { } }
} catch {
    Say "ERROR: $($_.Exception.Message)"
    $code = 1
}
exit $code
