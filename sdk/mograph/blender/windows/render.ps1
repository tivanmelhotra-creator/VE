# VE film renderer. Keep this file pure ASCII with CRLF line endings (Windows PowerShell 5.1).
param(
    [ValidateSet('', 'fast', 'final', 'turbo', 'eevee_hd', 'draft', 'smoke')][string]$Mode = '',
    [string]$Frames = '',
    [switch]$Fresh,
    [switch]$Resume,
    [switch]$EncodeOnly,
    [switch]$NoOpen,
    [switch]$Yes
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Root = $PSScriptRoot
$Out = Join-Path $Root 'output'
$Runtime = Join-Path $Root '_runtime'
$Utf8 = New-Object System.Text.UTF8Encoding($false)
$script:Log = $null
$script:Early = New-Object System.Collections.Generic.List[string]
$script:Keys = $env:VE_KEYS          # scripted key presses, used by the tests
$script:GpuArgs = @()

$Downloads = @(
    @{ Dir = 'Blender5.2'; File = 'blender-5.2.6-windows-x64.zip'; Sha = '005457c5228eb777adadc3587a8d8eef864cac730b92001f6cffd1918c1f033e' },
    @{ Dir = 'Blender4.5'; File = 'blender-4.5.18-windows-x64.zip'; Sha = 'a30713554b8fe83e92114d7792a75cbc5204333b6edd886852c82195572a6c34' }
)
$Mirrors = @(
    'https://mirror.clarkson.edu/blender',
    'https://ftp.nluug.nl/pub/graphics/blender',
    'https://ftp.halifax.rwth-aachen.de/blender',
    'https://mirrors.dotsrc.org/blender',
    'https://mirror.freedif.org/blender',
    'https://mirrors.ocf.berkeley.edu/blender',
    'https://mirrors.aliyun.com/blender',
    'https://mirrors.tuna.tsinghua.edu.cn/blender',
    'https://download.blender.org'
)

# ------------------------------------------------------------------ console and log
function Write-Log([string]$Text) {
    if ($script:Log) { $script:Log.WriteLine($Text) } else { $script:Early.Add($Text) }
}

function Say([string]$Text) {
    Write-Host $Text
    Write-Log $Text
}

function Open-Log([string]$Path) {
    if ($script:Log) { $script:Log.Dispose() }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
    $script:Log = New-Object System.IO.StreamWriter($Path, $false, $Utf8)
    $script:Log.AutoFlush = $true
    foreach ($line in $script:Early) { $script:Log.WriteLine($line) }
    $script:Early.Clear()
}

# ------------------------------------------------------------------ keys
function Test-Interactive {
    if ($script:Keys) { return $true }
    if ($Yes) { return $false }
    try { return -not [Console]::IsInputRedirected } catch { return $false }
}

function Read-Key([int]$Seconds) {
    # returns one upper case character, or '' after the timeout (0 = wait for ever)
    if ($script:Keys) {
        $k = $script:Keys.Substring(0, 1)
        $script:Keys = $script:Keys.Substring(1)
        if ($k -eq '.') { return '' }
        return $k.ToUpperInvariant()
    }
    $until = (Get-Date).AddSeconds($Seconds)
    while ($Seconds -eq 0 -or (Get-Date) -lt $until) {
        if ([Console]::KeyAvailable) { return ([string][Console]::ReadKey($true).KeyChar).ToUpperInvariant() }
        Start-Sleep -Milliseconds 100
    }
    return ''
}

function Read-Choice([string]$Prompt, [string[]]$Valid, [string]$Default, [int]$Seconds) {
    # Unknown keys re-prompt and stop the countdown. Without a keyboard the default is used.
    Say $Prompt
    if (-not (Test-Interactive)) { return $Default }
    $wait = $Seconds
    while ($true) {
        $k = Read-Key $wait
        if ($k -eq '' -and $wait -gt 0) { return $Default }
        if ($Valid -contains $k) { return $k }
        $wait = 0
        Say ('Please press one of: ' + ($Valid -join ' '))
    }
}

function Read-Line([string]$Prompt) {
    Say $Prompt
    if (-not (Test-Interactive)) { return '' }
    return [string](Read-Host)
}

# ------------------------------------------------------------------ finding Blender
function ConvertTo-BlenderVersion([string]$Text) {
    if ($Text -match 'Blender (\d+)\.(\d+)(\.(\d+))?') {
        $patch = 0
        if ($Matches[4]) { $patch = [int]$Matches[4] }
        return New-Object System.Version([int]$Matches[1], [int]$Matches[2], $patch)
    }
    return $null
}

function Get-BlenderScore($Version) {
    if ($null -eq $Version) { return 0 }
    $v = $Version
    if ($v.Major -lt 3 -or ($v.Major -eq 3 -and $v.Minor -lt 4)) { return 0 }
    if ($v.Major -ge 6) { return 40 }
    if (($v.Major -eq 5 -and $v.Minor -eq 2) -or ($v.Major -eq 4 -and $v.Minor -eq 5)) { return 100 }
    if ($v.Major -eq 5 -or ($v.Major -eq 4 -and $v.Minor -ge 2)) { return 80 }
    return 50
}

function ConvertFrom-DroppedPath([string]$Text) {
    $p = $Text.Trim()
    if ($p.StartsWith('& ')) { $p = $p.Substring(2).Trim() }
    $p = $p.Trim('"').Trim("'").Trim()
    if (-not $p) { return '' }
    if ($p -like '*.lnk') {
        try { $p = (New-Object -ComObject WScript.Shell).CreateShortcut($p).TargetPath } catch { }
    }
    if (Test-Path -LiteralPath $p -PathType Container) { $p = Join-Path $p 'blender.exe' }
    if ((Split-Path -Leaf $p) -eq 'blender-launcher.exe') { $p = Join-Path (Split-Path -Parent $p) 'blender.exe' }
    return $p
}

function Get-BlenderInfo([string]$Exe) {
    if (-not $Exe -or -not (Test-Path -LiteralPath $Exe -PathType Leaf)) { return $null }
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'     # a warning on stderr must not reject a good Blender
    try { $text = (& $Exe --version 2>$null | Out-String) } catch { $text = '' } finally { $ErrorActionPreference = $old }
    $version = ConvertTo-BlenderVersion $text
    $score = Get-BlenderScore $version
    if ($score -eq 0) { return $null }
    return New-Object PSObject -Property @{ Exe = $Exe; Version = $version; Score = $score }
}

function Select-BestBlender($Infos) {
    return @($Infos) | Where-Object { $_ } |
        Sort-Object -Property @{ Expression = 'Score'; Descending = $true }, @{ Expression = 'Version'; Descending = $true } |
        Select-Object -First 1
}

function Get-BlenderCacheDir {
    if ($env:LOCALAPPDATA) {
        $shared = Join-Path $env:LOCALAPPDATA 'VE\blender'
        try {
            New-Item -ItemType Directory -Force -Path $shared | Out-Null
            $probe = Join-Path $shared '.ve_write_test'
            [System.IO.File]::WriteAllText($probe, 'ok', $Utf8)
            Remove-Item -LiteralPath $probe -Force -ErrorAction SilentlyContinue
            return $shared
        } catch { }
    }
    $fallback = Join-Path $Runtime 'blender'
    New-Item -ItemType Directory -Force -Path $fallback | Out-Null
    return $fallback
}

function Get-QuickCandidates {
    if ($env:VE_BLENDER) { $env:VE_BLENDER }
    $saved = Join-Path $Runtime 'blender_path.txt'
    if (Test-Path -LiteralPath $saved) { ([string](Get-Content -LiteralPath $saved -Encoding UTF8 | Select-Object -First 1)).Trim() }
    if ($env:LOCALAPPDATA) {
        $shared = Join-Path $env:LOCALAPPDATA 'VE\blender'
        if (Test-Path -LiteralPath $shared) {
            Get-ChildItem -Path $shared -Filter blender.exe -Recurse -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }
        }
    }
    Get-ChildItem -Path (Join-Path $Runtime 'blender') -Filter blender.exe -Recurse -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }
    $cmd = Get-Command blender -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) { $cmd.Source }
    if ($env:OS -ne 'Windows_NT') { return }
    foreach ($hive in 'HKLM:', 'HKCU:') {
        foreach ($node in 'SOFTWARE', 'SOFTWARE\WOW6432Node') {
            Get-ItemProperty -Path "$hive\$node\Microsoft\Windows\CurrentVersion\Uninstall\*" -ErrorAction SilentlyContinue |
                Where-Object { $_.DisplayName -like 'Blender*' -and $_.InstallLocation } |
                ForEach-Object { Join-Path $_.InstallLocation 'blender.exe' }
        }
        $app = Get-ItemProperty -Path "$hive\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\blender.exe" -ErrorAction SilentlyContinue
        if ($app) { $app.'(default)' }
        Get-ChildItem -Path "$hive\SOFTWARE\BlenderFoundation" -ErrorAction SilentlyContinue | ForEach-Object {
            $p = Get-ItemProperty -Path $_.PSPath -ErrorAction SilentlyContinue
            if ($p.Install_Dir) { Join-Path $p.Install_Dir 'blender.exe' }
        }
    }
    $open = Get-ItemProperty -Path 'Registry::HKEY_CLASSES_ROOT\blendfile\shell\open\command' -ErrorAction SilentlyContinue
    if ($open -and $open.'(default)' -match '^"([^"]+)"') { ConvertFrom-DroppedPath $Matches[1] }
    foreach ($dir in [Environment]::GetFolderPath('StartMenu'), [Environment]::GetFolderPath('CommonStartMenu'),
                     [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('CommonDesktopDirectory')) {
        if ($dir) {
            Get-ChildItem -LiteralPath $dir -Filter '*lender*.lnk' -Recurse -ErrorAction SilentlyContinue |
                ForEach-Object { ConvertFrom-DroppedPath $_.FullName }
        }
    }
    $folders = @()
    $steam = Get-ItemProperty -Path 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue
    if ($steam.SteamPath) {
        $folders += Join-Path $steam.SteamPath 'steamapps\common\Blender'
        $vdf = Join-Path $steam.SteamPath 'steamapps\libraryfolders.vdf'
        if (Test-Path -LiteralPath $vdf) {
            Select-String -LiteralPath $vdf -Pattern '"path"\s+"([^"]+)"' | ForEach-Object {
                $folders += ($_.Matches[0].Groups[1].Value -replace '\\\\', '\') + '\steamapps\common\Blender'
            }
        }
    }
    if ($env:USERPROFILE) { $folders += Join-Path $env:USERPROFILE 'scoop\apps\blender*\current' }
    if ($env:ProgramData) {
        $folders += Join-Path $env:ProgramData 'scoop\apps\blender*\current'
        $folders += Join-Path $env:ProgramData 'chocolatey\lib\blender*\tools\blender*'
    }
    foreach ($f in $folders) {
        Get-ChildItem -Path (Join-Path $f 'blender.exe') -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }
    }
}

function Get-DriveCandidates([int]$Seconds = 20) {
    if ($env:OS -ne 'Windows_NT') { return }
    $clock = [Diagnostics.Stopwatch]::StartNew()
    foreach ($letter in 'C', 'D', 'E', 'F') {
        $drive = "${letter}:\"
        if (-not (Test-Path -LiteralPath $drive)) { continue }
        foreach ($pattern in 'Program Files\Blender Foundation\*\blender.exe', 'Blender*\blender.exe') {
            Get-ChildItem -Path ($drive + $pattern) -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }
        }
        $queue = New-Object System.Collections.Queue
        $queue.Enqueue(@($drive, 0))
        while ($queue.Count -gt 0 -and $clock.Elapsed.TotalSeconds -lt $Seconds) {
            $item = $queue.Dequeue()
            $exe = Join-Path $item[0] 'blender.exe'
            if (Test-Path -LiteralPath $exe) { $exe }
            if ($item[1] -ge 3) { continue }
            Get-ChildItem -LiteralPath $item[0] -Directory -ErrorAction SilentlyContinue | Where-Object {
                $_.Name -ne 'Windows' -and $_.Name -ne '$Recycle.Bin' -and -not ($_.Attributes -band [IO.FileAttributes]::ReparsePoint)
            } | ForEach-Object { $queue.Enqueue(@($_.FullName, ($item[1] + 1))) }
        }
    }
}

function Find-Blender {
    if ($env:VE_BLENDER) {                              # an explicit choice always wins
        $forced = Get-BlenderInfo $env:VE_BLENDER
        if ($forced) { return $forced }
        Say "VE_BLENDER does not point to a usable Blender: $($env:VE_BLENDER)"
    }
    Say 'Looking for Blender...'
    $infos = @(Get-QuickCandidates | Where-Object { $_ } | Select-Object -Unique | ForEach-Object { Get-BlenderInfo $_ })
    $best = Select-BestBlender $infos
    if ($best -and $best.Score -eq 100) { return $best }
    $infos += @(Get-DriveCandidates | Select-Object -Unique | ForEach-Object { Get-BlenderInfo $_ })
    return Select-BestBlender $infos
}

function Get-VerifiedDownload([string]$Dir, [string]$File, [string]$Sha, [string[]]$Bases, [string]$Folder) {
    New-Item -ItemType Directory -Force -Path $Folder | Out-Null
    $target = Join-Path $Folder $File
    if ((Test-Path -LiteralPath $target) -and (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -eq $Sha) { return $target }
    $curl = Get-Command curl.exe, curl -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $curl) { Say 'curl.exe was not found (Windows 10 or newer has it).'; return $null }
    $agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36'
    foreach ($base in $Bases) {
        $url = "$base/release/$Dir/$File"
        Say "Downloading $url"
        $old = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        & $curl.Source -L --fail --retry 2 --connect-timeout 10 --speed-limit 50000 --speed-time 20 -C - -A $agent --progress-bar -o $target $url
        $code = $LASTEXITCODE
        if (($code -eq 22 -or $code -eq 33 -or $code -eq 36) -and (Test-Path -LiteralPath $target)) {
            Say "  partial file rejected (curl exit $code), restarting fresh from the same mirror"
            Remove-Item -LiteralPath $target -Force -ErrorAction SilentlyContinue
            & $curl.Source -L --fail --retry 2 --connect-timeout 10 --speed-limit 50000 --speed-time 20 -A $agent --progress-bar -o $target $url
            $code = $LASTEXITCODE
        }
        $ErrorActionPreference = $old
        if ($code -ne 0) { Say "  failed (curl exit $code), trying the next mirror"; continue }
        if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -eq $Sha) { return $target }
        Say '  checksum mismatch, file deleted, trying the next mirror'
        Remove-Item -LiteralPath $target -Force
    }
    return $null
}

function Install-Blender {
    $cache = Get-BlenderCacheDir
    foreach ($d in $Downloads) {
        $zip = Get-VerifiedDownload $d.Dir $d.File $d.Sha $Mirrors $cache
        if (-not $zip) { continue }
        Say "Extracting Blender to $cache ..."
        $dest = $cache
        New-Item -ItemType Directory -Force -Path $dest | Out-Null
        $tar = Get-Command tar.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        $extracted = $false
        if ($tar) {
            $old = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            & $tar.Source -xf $zip -C $dest
            $tarCode = $LASTEXITCODE
            $ErrorActionPreference = $old
            if ($tarCode -eq 0) { $extracted = $true }
        }
        if (-not $extracted) {
            Expand-Archive -LiteralPath $zip -DestinationPath $dest -Force
        }
        $exe = Get-ChildItem -LiteralPath $dest -Filter blender.exe -Recurse | Sort-Object FullName -Descending | Select-Object -First 1
        if ($exe) { return Get-BlenderInfo $exe.FullName }
    }
    Say 'Automatic download failed. You can download it yourself from:'
    Say "  $($Mirrors[0])/release/$($Downloads[0].Dir)/$($Downloads[0].File)"
    return $null
}

function Resolve-Blender {
    $info = Find-Blender
    if ($info) { return $info }
    while (Test-Interactive) {
        for ($try = 0; $try -lt 3; $try++) {
            $line = Read-Line 'Blender was not found. Drag blender.exe (or its shortcut or folder) onto this window and press Enter. Press Enter alone to download it.'
            if (-not $line.Trim()) { break }
            $info = Get-BlenderInfo (ConvertFrom-DroppedPath $line)
            if ($info) { return $info }
            Say 'That is not a usable Blender (3.4 or newer).'
        }
        $info = Install-Blender
        if ($info) { return $info }
        if ((Read-Choice 'Press R to try again (drag and drop or download), Q to quit.' @('R', 'Q') 'Q' 0) -eq 'Q') { return $null }
    }
    return Install-Blender
}

# ------------------------------------------------------------------ running the pipeline
function ConvertTo-Argument([string]$Text) {
    # Windows command line quoting: backslashes double only before a quote
    if ($Text -notmatch '[\s"&()^]') { return $Text }
    $t = $Text -replace '(\\*)"', '$1$1\"'
    $t = $t -replace '(\\+)$', '$1$1'
    return '"' + $t + '"'
}

function Format-Progress([string]$Line) {
    if ($Line -notmatch '^\[VE:P\] stage=(\w+) done=(\d+) total=(\d+) pct=([\d.]+) eta=(-?\d+)') { return $null }
    $name = 'Rendering'
    if ($Matches[1] -eq 'encode') { $name = 'Encoding ' }
    $pct = [double]::Parse($Matches[4], [Globalization.CultureInfo]::InvariantCulture)
    $fill = [int][Math]::Floor($pct / 5)
    $bar = ('#' * $fill) + ('-' * (20 - $fill))
    $eta = '--:--'
    $s = [int]$Matches[5]
    if ($s -ge 0) { $eta = '{0}:{1:00}' -f [int][Math]::Floor($s / 60), ($s % 60) }
    if ($s -ge 3600) { $eta = '{0}h{1:00}m' -f [int][Math]::Floor($s / 3600), [int][Math]::Floor(($s % 3600) / 60) }
    return '{0}  [{1}] {2,5:0.0} %  {3}/{4}  ETA {5}' -f $name, $bar, $pct, $Matches[2], $Matches[3], $eta
}

function Invoke-Pipeline([string]$Exe, [string]$RenderMode, [string]$Stage, [string[]]$Extra) {
    $result = Join-Path (Join-Path (Join-Path $Out $script:Id) $RenderMode) 'job_result.json'
    Remove-Item -LiteralPath $result -Force -ErrorAction SilentlyContinue
    $list = @($script:GpuArgs) + @('-b', '--factory-startup', '--python-exit-code', '1',
        '-P', (Join-Path $Root 'mograph/blender/pipeline.py'), '--',
        '--project', (Join-Path $Root 'project'), '--out', $Out, '--mode', $RenderMode, '--stage', $Stage) + @($Extra)
    if ($Frames) { $list += @('--frames', $Frames) }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Exe
    $psi.Arguments = (@($list | Where-Object { $_ -ne $null -and $_ -ne '' } | ForEach-Object { ConvertTo-Argument $_ }) -join ' ')
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = $Utf8
    $psi.StandardErrorEncoding = $Utf8
    Write-Log "> $Exe $($psi.Arguments)"
    $process = [System.Diagnostics.Process]::Start($psi)
    $errors = $process.StandardError.ReadToEndAsync()
    $tail = New-Object System.Collections.Generic.Queue[string]
    $bar = $false
    $last = 'starting'
    $quiet = Get-Date
    try {
        $read = $process.StandardOutput.ReadLineAsync()
        while ($true) {
            if (-not $read.Wait(1000)) {
                if (((Get-Date) - $quiet).TotalSeconds -ge 60) {
                    if ($bar) { Write-Host ''; $bar = $false }
                    Say "still working (last: $last)"
                    $quiet = Get-Date
                }
                continue
            }
            $line = $read.Result
            if ($null -eq $line) { break }
            $quiet = Get-Date
            Write-Log $line
            $shown = Format-Progress $line
            if ($shown) {
                Write-Host -NoNewline ("`r" + $shown + '   ')
                $bar = $true
                $last = $shown
            } else {
                $tail.Enqueue($line)
                if ($tail.Count -gt 15) { [void]$tail.Dequeue() }
                if ($line -match '^\[VE\]') {
                    if ($bar) { Write-Host ''; $bar = $false }
                    Write-Host $line
                }
            }
            $read = $process.StandardOutput.ReadLineAsync()
        }
        $process.WaitForExit()
    } finally {
        if (-not $process.HasExited) { try { $process.Kill() } catch { } }
    }
    if ($bar) { Write-Host '' }
    Write-Log $errors.Result
    $job = $null
    if (Test-Path -LiteralPath $result) {
        try { $job = Get-Content -LiteralPath $result -Raw -Encoding UTF8 | ConvertFrom-Json } catch { }
    }
    if (-not $job) {
        $job = New-Object PSObject -Property @{ status = 'failed'; code = 'E_CRASH'; message = 'Blender stopped without a result'; hint = 'see the log' }
    }
    if ($job.status -ne 'ok') {
        Say ''
        Say '--- last lines from Blender ---'
        foreach ($l in $tail) { Say $l }
        $errorLines = @($errors.Result -split "`n" | Where-Object { $_.Trim() } | Select-Object -Last 8)
        foreach ($l in $errorLines) { Say $l.TrimEnd() }
        Say "PROBLEM $($job.code): $($job.message)"
    }
    return $job
}

# ------------------------------------------------------------------ audio, mode, GPU
function Find-Narration {
    $types = @('.mp3', '.wav', '.m4a', '.ogg')
    $all = @(Get-ChildItem -LiteralPath $Root -File | Where-Object { $types -contains $_.Extension.ToLowerInvariant() } | Sort-Object Name)
    $named = @($all | Where-Object { $_.BaseName -eq 'narration' })
    if ($named.Count -eq 1) { return $named[0].FullName }
    if ($all.Count -eq 1) { return $all[0].FullName }
    if ($all.Count -gt 1) {
        $shown = @($all | Select-Object -First 9)
        $text = 'More than one audio file. Which one is the narration?'
        for ($i = 0; $i -lt $shown.Count; $i++) { $text += "`n  $($i + 1)) $($shown[$i].Name)" }
        $text += "`n  S) none (silent video)"
        if (-not (Test-Interactive)) { throw 'several audio files next to run_render.bat; rename the right one to narration.mp3' }
        $valid = @(1..$shown.Count | ForEach-Object { "$_" }) + 'S'
        $k = Read-Choice $text $valid 'S' 0
        if ($k -eq 'S') { return 'none' }
        return $shown[[int]$k - 1].FullName
    }
    $packed = @(Get-ChildItem -LiteralPath (Join-Path $Root 'project/assets') -Filter 'narration.*' -File -ErrorAction SilentlyContinue)
    if ($packed.Count -gt 0) { return '' }
    Say 'WARNING: no narration file found. The video will be SILENT.'
    Say '         Put your MP3 next to run_render.bat and run again; only the video is re-encoded.'
    return ''
}

function Get-Estimate($Probe, [string]$Name) {
    $minutes = $null
    if ($Probe -and $Probe.estimates) { $minutes = $Probe.estimates.$Name }
    if ($null -eq $minutes) { return 'time not measured yet' }
    return 'about {0} min' -f [Math]::Max(1, [int][Math]::Ceiling([double]$minutes))
}

function Select-Mode($DraftProbe, [switch]$AllowQuit) {
    $default = 'draft'
    if ($DraftProbe.state -eq 'complete') { $default = 'turbo' }
    while ($true) {
        $step1Text = @"

Step 1 - Choose workflow:
  1) Preview       540p   Workbench, fast motion/text check  ($(Get-Estimate $DraftProbe 'draft'))
  2) Final render         choose EEVEE or Cycles (720p/1080p)
"@
        if ($AllowQuit) {
            $step1Text += "`n  Q) Quit`nPress 1, 2 or Q:"
            $k1 = Read-Choice $step1Text @('1', '2', 'Q') 'Q' 0
            if ($k1 -eq 'Q') { return 'quit' }
        } else {
            $step1Text += "`nPress 1 or 2. Starting '$default' automatically in 15 seconds..."
            $k1 = Read-Choice $step1Text @('1', '2') 'DEFAULT' 15
            if ($k1 -eq 'DEFAULT') { return $default }
        }
        if ($k1 -eq '1') { return 'draft' }

        while ($true) {
            $step2Text = @"

Step 2 - Choose render engine:
  1) EEVEE   fast GPU raster   720p ($(Get-Estimate $DraftProbe 'turbo')) / 1080p ($(Get-Estimate $DraftProbe 'eevee_hd'))
  2) Cycles  realistic, slower 720p ($(Get-Estimate $DraftProbe 'fast')) / 1080p ($(Get-Estimate $DraftProbe 'final'))
  B) Back
Press 1, 2 or B:
"@
            $k2 = Read-Choice $step2Text @('1', '2', 'B') '1' 0
            if ($k2 -eq 'B') { break }
            $m720 = if ($k2 -eq '1') { 'turbo' } else { 'fast' }
            $m1080 = if ($k2 -eq '1') { 'eevee_hd' } else { 'final' }
            $eng = if ($k2 -eq '1') { 'EEVEE' } else { 'Cycles' }
            $step3Text = @"

Step 3 - Choose $eng resolution:
  1) 720p   ($m720)   ($(Get-Estimate $DraftProbe $m720))
  2) 1080p  ($m1080)  ($(Get-Estimate $DraftProbe $m1080))
  B) Back
Press 1, 2 or B:
"@
            $k3 = Read-Choice $step3Text @('1', '2', 'B') '1' 0
            if ($k3 -eq 'B') { continue }
            if ($k3 -eq '1') { return $m720 }
            return $m1080
        }
    }
}

function Test-OtherGpu {
    if ($env:OS -ne 'Windows_NT') { return $false }
    try { return [bool](Get-CimInstance Win32_VideoController | Where-Object { $_.Name -match 'NVIDIA|AMD|Radeon' }) } catch { return $false }
}

function Switch-Gpu($Blender, $Probe, [string]$RenderMode) {
    if ($Probe.gpu -notmatch 'Intel' -or -not (Test-OtherGpu) -or -not (Test-Interactive)) { return $Probe }
    if ((Read-Choice 'Blender is using the slow Intel GPU. Switch Blender to the NVIDIA GPU? [Y/N]' @('Y', 'N') 'N' 0) -ne 'Y') { return $Probe }
    $path = 'HKCU:\Software\Microsoft\DirectX\UserGpuPreferences'
    if (-not (Test-Path $path)) { New-Item -Path $path -Force | Out-Null }
    New-ItemProperty -Path $path -Name $Blender -Value 'GpuPreference=2;' -PropertyType String -Force | Out-Null
    Say 'Done. You can undo this in Windows Settings > System > Display > Graphics.'
    $again = Invoke-Pipeline $Blender $RenderMode 'probe' @()
    if ($again.status -eq 'ok' -and $again.gpu -notmatch 'Intel') { return $again }
    $script:GpuArgs = @('--gpu-backend', 'vulkan')
    $again = Invoke-Pipeline $Blender $RenderMode 'probe' @()
    if ($again.status -eq 'ok' -and $again.gpu -notmatch 'Intel') { return $again }
    $script:GpuArgs = @()
    Say 'Blender still uses the Intel GPU. Rendering continues on it.'
    return $Probe
}

# ------------------------------------------------------------------ main flow
function Get-Plan($Probe) {
    # decide what to do with what is already on disk: render, encode, open or quit
    $plan = @{ Do = 'render'; Extra = @() }
    if ($Fresh) { $plan.Extra = @('--fresh'); return $plan }
    if ($EncodeOnly) { $plan.Do = 'encode'; return $plan }
    switch ($Probe.state) {
        'complete' {
            if (-not $Probe.same_overlay -or -not $Probe.video) { $plan.Do = 'encode'; return $plan }
            $k = Read-Choice "This video is already finished. [O]pen  [E]ncode again  [F]resh render" @('O', 'E', 'F') 'O' 15
            if ($k -eq 'O') { $plan.Do = 'open' } elseif ($k -eq 'E') { $plan.Do = 'encode' } else { $plan.Extra = @('--fresh') }
        }
        'partial' {
            if ($Resume) { return $plan }
            $pct = [int](100 * $Probe.done / $Probe.total)
            $k = Read-Choice "Found $($Probe.done) of $($Probe.total) frames ($pct %). [R]esume  [F]resh  [B]ack" @('R', 'F', 'B') 'R' 15
            if ($k -eq 'F') { $plan.Extra = @('--fresh') } elseif ($k -eq 'B') { $plan.Do = 'back' }
        }
        'stale' {
            $what = @($Probe.changed) -join ', '
            $k = Read-Choice "The frames on disk are out of date. Changed: $what. [F]resh  [K]eep old frames anyway  [B]ack" @('F', 'K', 'B') 'B' 0
            if ($k -eq 'F') { $plan.Extra = @('--fresh') }
            elseif ($k -eq 'K') { $plan.Extra = @('--keep-stale') }
            elseif (Test-Interactive) { $plan.Do = 'back' }
            else { Say 'Run again with -Fresh to render the new version (old frames are kept).'; $plan.Do = 'quit' }
        }
    }
    return $plan
}

function Invoke-Film($Blender, [string]$RenderMode, $Plan, [string[]]$AudioArgs) {
    # returns @{ Code; Mode }. Encoding never renders and nothing moves to the CPU on its own.
    $extra = @($Plan.Extra)
    $render = ($Plan.Do -eq 'render')
    while ($render) {
        $job = Invoke-Pipeline $Blender $RenderMode 'render' ($extra + $AudioArgs)
        $extra = @($extra | Where-Object { $_ -ne '--fresh' })      # a retry resumes
        if ($job.status -eq 'ok') { break }
        switch ($job.code) {
            'E_GPU' {
                $k = Read-Choice 'The GPU could not be used. [T] try Turbo  [C] slow CPU rendering  [Q] quit' @('T', 'C', 'Q') 'Q' 0
                if ($k -eq 'T') { $RenderMode = 'turbo' }
                elseif ($k -eq 'C') {
                    if ((Read-Line 'CPU rendering can take a whole day. Type CPU and press Enter to confirm.') -cne 'CPU') { return @{ Code = 1; Mode = $RenderMode } }
                    $extra += '--cpu-ok'
                } else { return @{ Code = 1; Mode = $RenderMode } }
            }
            'E_OOM' {
                if ((Read-Choice 'The GPU ran out of memory. [T] use Turbo  [Q] quit' @('T', 'Q') 'Q' 0) -ne 'T') { return @{ Code = 1; Mode = $RenderMode } }
                $RenderMode = 'turbo'
            }
            { $_ -eq 'E_FRAMES' -or $_ -eq 'E_CRASH' } {
                if ((Read-Choice 'Rendering stopped. Finished frames are kept. [R]esume  [Q]uit' @('R', 'Q') 'Q' 0) -ne 'R') { return @{ Code = 1; Mode = $RenderMode } }
            }
            default { return @{ Code = 1; Mode = $RenderMode } }
        }
    }
    if ($render -and $RenderMode -ne 'draft' -and $RenderMode -ne 'smoke') {
        $job = Invoke-Pipeline $Blender $RenderMode 'export' @()
        if ($job.status -ne 'ok') { Say 'The .blend/.fbx export failed; the video is not affected.' }
    }
    while ($true) {
        try {
            $diEnc = New-Object System.IO.DriveInfo([System.IO.Path]::GetPathRoot((Resolve-Path -LiteralPath $Out).Path))
            $freeEncGb = [Math]::Round($diEnc.AvailableFreeSpace / 1GB, 2)
            if ($freeEncGb -lt 0.5) {
                Say "[FAIL] Free disk space before encode is too low ($freeEncGb GB). Free at least 1 GB so MP4 encoding does not truncate."
                return @{ Code = 1; Mode = $RenderMode }
            }
        } catch { }
        $job = Invoke-Pipeline $Blender $RenderMode 'encode' $AudioArgs
        if ($job.status -eq 'ok') { Say "VIDEO: $($job.output)"; return @{ Code = 0; Mode = $RenderMode } }
        if ($job.code -eq 'E_AUDIO') {
            if ((Read-Choice 'The narration cannot be used. [S]ilent video  [Q]uit' @('S', 'Q') 'Q' 0) -ne 'S') { return @{ Code = 1; Mode = $RenderMode } }
            $AudioArgs = @('--audio', 'none')
            continue
        }
        $k = Read-Choice 'Encoding failed; the frames are kept. [E]ncode again  [L]og  [Q]uit' @('E', 'L', 'Q') 'Q' 0
        if ($k -eq 'L') { try { Invoke-Item -LiteralPath $script:LogPath } catch { Say $script:LogPath } }
        elseif ($k -ne 'E') { return @{ Code = 1; Mode = $RenderMode } }
    }
}

function Test-Prerequisites {
    $ok = $true
    # 1. Check extracted folder (not run directly inside ZIP)
    if (Test-Path -LiteralPath (Join-Path $Root 'project/film.json')) {
        Say '[OK]   Project folder extracted'
    } else {
        Say '[FAIL] project/film.json not found - extract the entire ZIP before running run_render.bat'
        $ok = $false
    }
    # 2. Check folder writability
    try {
        New-Item -ItemType Directory -Force -Path $Out | Out-Null
        $probeFile = Join-Path $Out '.ve_write_check'
        [System.IO.File]::WriteAllText($probeFile, 'ok', $Utf8)
        Remove-Item -LiteralPath $probeFile -Force -ErrorAction SilentlyContinue
        Say '[OK]   Output folder is writable'
    } catch {
        Say "[FAIL] Output folder is not writable: $Out (move the folder out of Program Files)"
        $ok = $false
    }
    # 3. Check path length
    if ($Root.Length -gt 140) {
        Say "[WARN] Folder path is long ($($Root.Length) chars); consider moving closer to C:\VE"
    } else {
        Say "[OK]   Folder path length ($($Root.Length) chars)"
    }
    # 4. Check free disk space
    try {
        $driveRoot = [System.IO.Path]::GetPathRoot((Resolve-Path -LiteralPath $Out).Path)
        $di = New-Object System.IO.DriveInfo($driveRoot)
        $freeGb = [Math]::Round($di.AvailableFreeSpace / 1GB, 1)
        if ($freeGb -lt 1.0) {
            Say "[FAIL] Free disk space is critically low ($freeGb GB). Free at least 5 GB for 1080p frames + MP4 encode."
            $ok = $false
        } elseif ($freeGb -lt 5.0) {
            Say "[WARN] Low free disk space ($freeGb GB); 1080p EEVEE/Cycles frames + MP4 encode usually need 5-6 GB."
        } else {
            Say "[OK]   Free disk space ($freeGb GB)"
        }
    } catch { }
    # 5. Check GPU presence on Windows
    if ($env:OS -eq 'Windows_NT') {
        try {
            $gpus = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
            if ($gpus -match 'NVIDIA|AMD|Radeon') {
                Say "[OK]   Discrete GPU detected: $($gpus -join ', ')"
            } elseif ($gpus.Count -gt 0) {
                Say "[WARN] No discrete NVIDIA/AMD GPU detected ($($gpus -join ', ')); prefer Preview or EEVEE (Cycles will be slow)."
            } else {
                Say '[WARN] Could not detect a GPU; Cycles rendering will be very slow.'
            }
        } catch { }
    }
    return $ok
}

function New-FeedbackBundle([string]$ModeName, $BlenderInfo, [string]$GpuName) {
    try {
        $projOut = Join-Path $Out $script:Id
        $modeDir = Join-Path $projOut $ModeName
        $stage = Join-Path $projOut '_feedback_stage'
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
        New-Item -ItemType Directory -Force -Path $stage | Out-Null

        $infoObj = [ordered]@{
            project_id      = $script:Id
            mode            = $ModeName
            blender_version = if ($BlenderInfo) { "$($BlenderInfo.Version)" } else { 'unknown' }
            gpu             = if ($GpuName) { $GpuName } else { 'unknown' }
            timestamp       = (Get-Date -Format s)
        }
        [System.IO.File]::WriteAllText((Join-Path $stage 'system_info.json'), ($infoObj | ConvertTo-Json -Depth 4), $Utf8)

        $jr = Join-Path $modeDir 'job_result.json'
        if (Test-Path -LiteralPath $jr) { Copy-Item -LiteralPath $jr -Destination (Join-Path $stage 'job_result.json') -Force }

        $logSrc = Join-Path $modeDir 'render.log'
        if (Test-Path -LiteralPath $logSrc) {
            $logText = Get-Content -LiteralPath $logSrc -Raw -Encoding UTF8 -ErrorAction SilentlyContinue
            if ($logText) {
                $logText = $logText -replace '([A-Za-z]:\\Users\\)[^\\/\s"]+', '$1<USER>'
                $logText = $logText -replace '([A-Za-z]:/Users/)[^/\\\s"]+', '$1<USER>'
                if ($env:USERNAME) {
                    $esc = [regex]::Escape($env:USERNAME)
                    $logText = $logText -replace "(?i)(Users[\\/])$esc", '$1<USER>'
                }
                [System.IO.File]::WriteAllText((Join-Path $stage 'render.log'), $logText, $Utf8)
            }
        }

        $qaDir = Join-Path $Root 'qa'
        if (Test-Path -LiteralPath $qaDir) {
            Get-ChildItem -LiteralPath $qaDir -Filter '*.png' -File -ErrorAction SilentlyContinue | ForEach-Object {
                Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $stage $_.Name) -Force
            }
        }

        $bundlePath = Join-Path $projOut 'feedback_for_agent.zip'
        if (Test-Path -LiteralPath $bundlePath) { Remove-Item -LiteralPath $bundlePath -Force }
        Compress-Archive -Path (Join-Path $stage '*') -DestinationPath $bundlePath -Force
        Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
        Say "Feedback bundle ready: $bundlePath"
        return $bundlePath
    } catch {
        Say "NOTE: could not create feedback_for_agent.zip ($($_.Exception.Message))"
        return $null
    }
}

function Invoke-Main {
    New-Item -ItemType Directory -Force -Path $Out | Out-Null
    $lock = $null
    try {
        try { $lock = [System.IO.File]::Open((Join-Path $Out '.lock'), 'OpenOrCreate', 'ReadWrite', 'None') }
        catch { Write-Host 'Another render window is already open for this folder.'; return 1 }
        Say "VE renderer $(Get-Date -Format s)"
        if (-not (Test-Prerequisites)) { return 1 }
        $meta = (Get-Content -LiteralPath (Join-Path $Root 'project/film.json') -Raw -Encoding UTF8 | ConvertFrom-Json).meta
        $script:Id = $meta.id
        $audio = Find-Narration
        $audioArgs = @()
        if ($audio) { $audioArgs = @('--audio', $audio); Say "Narration: $audio" }
        $info = Resolve-Blender
        if (-not $info) { Say 'No usable Blender. Nothing was rendered.'; return 1 }
        Say "Blender $($info.Version): $($info.Exe)"
        if ($info.Score -eq 50) { Say 'NOTE: this is an older Blender; the picture can differ. 5.2 LTS is recommended.' }
        if ($info.Score -eq 40) { Say 'NOTE: this Blender is newer than anything tested.' }
        New-Item -ItemType Directory -Force -Path $Runtime | Out-Null
        [System.IO.File]::WriteAllText((Join-Path $Runtime 'blender_path.txt'), $info.Exe, $Utf8)

        $chosen = $Mode
        while ($true) {
            if (-not $chosen) {
                $draft = Invoke-Pipeline $info.Exe 'draft' 'probe' $audioArgs
                if ($draft.status -ne 'ok') { return 1 }
                $chosen = Select-Mode $draft
            }
            $script:LogPath = Join-Path $Out "$($script:Id)/$chosen/render.log"
            Open-Log $script:LogPath
            $probe = Invoke-Pipeline $info.Exe $chosen 'probe' $audioArgs
            if ($probe.status -ne 'ok') { return 1 }
            Say "Graphics used by Blender: $($probe.gpu)"
            $probe = Switch-Gpu $info.Exe $probe $chosen
            if ($probe.audio_error) {
                Say "Narration problem: $($probe.audio_error)"
                $k = Read-Choice '[U]se it anyway  [S]ilent video  [Q]uit' @('U', 'S', 'Q') 'Q' 0
                if ($k -eq 'Q') { return 1 }
                if ($k -eq 'U') { $audioArgs += '--audio-ok' } else { $audioArgs = @('--audio', 'none') }
            }
            $plan = Get-Plan $probe
            if ($plan.Do -eq 'back') { $chosen = ''; continue }
            if ($plan.Do -eq 'quit') { return 1 }
            if ($plan.Do -eq 'open') { $done = @{ Code = 0; Mode = $chosen }; Say "VIDEO: $($probe.video_path)" }
            else { $done = Invoke-Film $info.Exe $chosen $plan $audioArgs }
            if ($done.Code -ne 0) { Say "Log file: $($script:LogPath)"; return 1 }
            if ($done.Mode -eq 'draft') {
                [void](New-FeedbackBundle $done.Mode $info $probe.gpu)
            }
            if ($done.Mode -eq 'draft' -and (Test-Interactive) -and -not $Mode) {
                Say 'Draft is ready. Choose the next render mode (or Q to quit):'
                $next = Select-Mode (Invoke-Pipeline $info.Exe 'draft' 'probe' $audioArgs) -AllowQuit
                if ($next -ne 'quit') { $chosen = $next; continue }
            }
            Say "DONE. Output folder: $(Join-Path $Out $script:Id)"
            if (-not $NoOpen) { try { Invoke-Item -LiteralPath (Join-Path $Out $script:Id) } catch { } }
            return 0
        }
    } catch {
        Say "ERROR: $($_.Exception.Message)"
        Write-Log $_.ScriptStackTrace
        return 1
    } finally {
        if ($script:Log) { $script:Log.Dispose(); $script:Log = $null }
        if ($lock) { $lock.Dispose() }
    }
}

if ($MyInvocation.InvocationName -ne '.') { exit (Invoke-Main) }
