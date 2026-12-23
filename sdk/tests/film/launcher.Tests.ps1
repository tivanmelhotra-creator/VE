# Pester 5:  Invoke-Pester sdk/tests/film/launcher.Tests.ps1
BeforeAll {
    . (Join-Path $PSScriptRoot '../../mograph/blender/windows/render.ps1')
    function Say([string]$Text) { }          # keep the test output clean
}

Describe 'Blender version and score' {
    It 'rejects 3.3 and accepts 3.4' {
        Get-BlenderScore (ConvertTo-BlenderVersion 'Blender 3.3.21') | Should -Be 0
        Get-BlenderScore (ConvertTo-BlenderVersion 'Blender 3.4.0') | Should -BeGreaterThan 0
    }
    It 'compares versions as numbers, so 4.10 is newer than 4.9' {
        (ConvertTo-BlenderVersion 'Blender 4.10.0') | Should -BeGreaterThan (ConvertTo-BlenderVersion 'Blender 4.9.0')
    }
    It 'gives the LTS releases the top score' {
        Get-BlenderScore (ConvertTo-BlenderVersion 'Blender 5.2.3 LTS') | Should -Be 100
        Get-BlenderScore (ConvertTo-BlenderVersion 'Blender 4.5.9') | Should -Be 100
        Get-BlenderScore (ConvertTo-BlenderVersion 'Blender 4.2.1') | Should -Be 80
        Get-BlenderScore (ConvertTo-BlenderVersion 'Blender 3.6.0') | Should -Be 50
        Get-BlenderScore (ConvertTo-BlenderVersion 'Blender 6.0.0') | Should -Be 40
    }
    It 'picks the best candidate, not the first' {
        $a = New-Object PSObject -Property @{ Exe = 'a'; Version = [version]'3.6.0'; Score = 50 }
        $b = New-Object PSObject -Property @{ Exe = 'b'; Version = [version]'4.5.0'; Score = 100 }
        $c = New-Object PSObject -Property @{ Exe = 'c'; Version = [version]'5.2.3'; Score = 100 }
        (Select-BestBlender @($a, $b, $c)).Exe | Should -Be 'c'
    }
}

Describe 'dropped paths' {
    It 'strips quotes, spaces and a leading ampersand' {
        ConvertFrom-DroppedPath '  & "/x y/blender.exe"  ' | Should -Be '/x y/blender.exe'
        ConvertFrom-DroppedPath "'/x/blender.exe'" | Should -Be '/x/blender.exe'
    }
    It 'appends blender.exe to a folder' {
        ConvertFrom-DroppedPath "$TestDrive" | Should -Be (Join-Path "$TestDrive" 'blender.exe')
    }
    It 'uses blender.exe instead of blender-launcher.exe' {
        ConvertFrom-DroppedPath (Join-Path "$TestDrive" 'blender-launcher.exe') | Should -Be (Join-Path "$TestDrive" 'blender.exe')
    }
}

Describe 'menu keys' {
    AfterEach { $script:Keys = $null }
    It 'ignores unknown keys instead of starting the default' {
        $script:Keys = 'x.4'
        Read-Choice 'pick' @('1', '2', '3', '4') '1' 15 | Should -Be '4'
    }
    It 'uses the default on timeout' {
        $script:Keys = '.'
        Read-Choice 'pick' @('1', '4') '4' 15 | Should -Be '4'
    }
    It 'offers Draft by default until a Draft is complete' {
        $script:Keys = '.'
        Select-Mode ([pscustomobject]@{ state = 'none' }) | Should -Be 'draft'
        $script:Keys = '.'
        Select-Mode ([pscustomobject]@{ state = 'complete' }) | Should -Be 'turbo'
    }
    It 'asks Resume or Fresh for a partial render' {
        $script:Keys = 'f'
        (Get-Plan ([pscustomobject]@{ state = 'partial'; done = 5; total = 10 })).Extra | Should -Be '--fresh'
        $script:Keys = 'r'
        (Get-Plan ([pscustomobject]@{ state = 'partial'; done = 5; total = 10 })).Do | Should -Be 'render'
    }
    It 'only re-encodes when text or narration changed' {
        (Get-Plan ([pscustomobject]@{ state = 'complete'; same_overlay = $false; video = $true })).Do | Should -Be 'encode'
    }
}

Describe 'no CPU without typing CPU' {
    BeforeEach {
        $script:Calls = @()
        function Invoke-Pipeline($Exe, $RenderMode, $Stage, $Extra) {
            $script:Calls += "$Stage $($Extra -join ' ')"
            [pscustomobject]@{ status = 'failed'; code = 'E_GPU' }
        }
    }
    AfterEach { $script:Keys = $null }
    It 'quits when the word is not typed' {
        $script:Keys = 'c'
        function Read-Line($Prompt) { 'yes' }
        (Invoke-Film 'b' 'fast' @{ Do = 'render'; Extra = @() } @()).Code | Should -Be 1
        ($script:Calls -join ';') | Should -Not -Match 'cpu-ok'
    }
    It 'never starts a render when encoding fails' {
        function Invoke-Pipeline($Exe, $RenderMode, $Stage, $Extra) {
            $script:Calls += $Stage
            [pscustomobject]@{ status = 'failed'; code = 'E_ENCODE' }
        }
        $script:Keys = 'eq'
        (Invoke-Film 'b' 'turbo' @{ Do = 'encode'; Extra = @() } @()).Code | Should -Be 1
        $script:Calls | Should -Be @('encode', 'encode')
    }
}

Describe 'progress and arguments' {
    It 'draws one progress line' {
        Format-Progress '[VE:P] stage=encode done=812 total=2427 pct=33.5 eta=74' | Should -Match 'Encoding .*33\.5 %.*1:14'
        Format-Progress 'something else' | Should -BeNullOrEmpty
    }
    It 'quotes arguments with spaces and parentheses' {
        ConvertTo-Argument 'D:\a (1) & b\x' | Should -Be '"D:\a (1) & b\x"'
    }
}

Describe 'mirror download' {
    BeforeAll {
        $payload = 'blender-zip-stand-in'
        $script:Sha = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash(
            [Text.Encoding]::ASCII.GetBytes($payload))).Replace('-', '')
        $script:Port = Get-Random -Minimum 20000 -Maximum 40000
        $script:Server = Start-Job -ArgumentList $script:Port, $payload -ScriptBlock {
            param($Port, $Payload)
            $listener = New-Object System.Net.HttpListener
            $listener.Prefixes.Add("http://127.0.0.1:$Port/")
            $listener.Start()
            'ready'
            while ($true) {
                $context = $listener.GetContext()
                if ($context.Request.Url.AbsolutePath -like '/good/*') {
                    $bytes = [Text.Encoding]::ASCII.GetBytes($Payload)
                    $context.Response.OutputStream.Write($bytes, 0, $bytes.Length)
                } else { $context.Response.StatusCode = 403 }
                $context.Response.Close()
            }
        }
        while (-not (Receive-Job $script:Server)) { Start-Sleep -Milliseconds 100 }
    }
    AfterAll { Stop-Job $script:Server; Remove-Job $script:Server -Force }
    It 'skips a mirror that answers 403' {
        $base = "http://127.0.0.1:$($script:Port)"
        $file = Get-VerifiedDownload 'Blender5.2' 'b.zip' $script:Sha @("$base/blocked", "$base/good") (Join-Path "$TestDrive" 'dl')
        $file | Should -Not -BeNullOrEmpty
        Get-Content -LiteralPath $file -Raw | Should -Be 'blender-zip-stand-in'
    }
    It 'rejects a wrong checksum' {
        $base = "http://127.0.0.1:$($script:Port)"
        Get-VerifiedDownload 'Blender5.2' 'c.zip' ('0' * 64) @("$base/good") (Join-Path "$TestDrive" 'dl2') | Should -BeNullOrEmpty
    }
}

Describe 'WIN-01 Invoke-Main after Draft and AST check' {
    AfterEach { $script:Keys = $null }
    It 'runs Invoke-Main through Draft then Q with exit code 0' {
        $tmpRoot = Join-Path "$TestDrive" 'win01_proj'
        New-Item -ItemType Directory -Force -Path (Join-Path $tmpRoot 'project') | Out-Null
        '{"meta":{"id":"demo_win01"}}' | Set-Content -LiteralPath (Join-Path $tmpRoot 'project/film.json') -Encoding UTF8
        $oldRoot = $Root; $oldOut = $Out; $oldRuntime = $Runtime; $oldMode = $Mode; $oldNoOpen = $NoOpen
        try {
            $Root = $tmpRoot
            $Out = Join-Path $tmpRoot 'out'
            $Runtime = Join-Path $tmpRoot '_runtime'
            $Mode = ''
            $NoOpen = $true
            $script:Keys = '1q'
            function Find-Narration { $null }
            function Resolve-Blender { [pscustomobject]@{ Exe = 'blender.exe'; Version = [version]'5.2.6'; Score = 100 } }
            function Test-Interactive { $true }
            function Switch-Gpu($Exe, $Probe, $RenderMode) { $Probe }
            function Invoke-Pipeline($Exe, $RenderMode, $Stage, $Extra) {
                if ($Stage -eq 'probe') {
                    return [pscustomobject]@{ status = 'ok'; state = 'none'; gpu = 'GPU'; video = $false; done = 0; total = 10; same_overlay = $true; estimates = @{} }
                }
                return [pscustomobject]@{ status = 'ok'; video_path = 'out/demo.mp4' }
            }
            Invoke-Main | Should -Be 0
        } finally {
            $Root = $oldRoot; $Out = $oldOut; $Runtime = $oldRuntime; $Mode = $oldMode; $NoOpen = $oldNoOpen
        }
    }
    It 'defines every custom function invoked in render.ps1' {
        $ps1Path = Join-Path $PSScriptRoot '../../mograph/blender/windows/render.ps1'
        $tokens = $null; $errors = $null
        $ast = [System.Management.Automation.Language.Parser]::ParseFile($ps1Path, [ref]$tokens, [ref]$errors)
        $errors | Should -BeNullOrEmpty
        $defined = @{}
        $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] }, $true) | ForEach-Object { $defined[$_.Name] = $true }
        $cmds = $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.CommandAst] }, $true) |
            ForEach-Object { $_.GetCommandName() } | Where-Object { $_ -and $_ -match '^[A-Za-z]+-[A-Za-z]+' } | Sort-Object -Unique
        # These cmdlets ship with Windows only; render.ps1 guards their use with $env:OS.
        if ($env:OS -ne 'Windows_NT') { $cmds = $cmds | Where-Object { $_ -ne 'Get-CimInstance' } }
        $missing = @()
        foreach ($c in $cmds) {
            if (-not $defined.ContainsKey($c) -and -not (Get-Command $c -ErrorAction SilentlyContinue)) {
                $missing += $c
            }
        }
        $missing | Should -BeNullOrEmpty
    }
}

Describe 'WIN-03 shared Blender cache' {
    It 'caches Blender in LOCALAPPDATA\VE\blender and finds it from Get-QuickCandidates' {
        $tmpLocal = Join-Path $TestDrive 'localappdata'
        $oldLocal = $env:LOCALAPPDATA
        try {
            $env:LOCALAPPDATA = $tmpLocal
            $cache = Get-BlenderCacheDir
            $cache | Should -Be (Join-Path $tmpLocal 'VE\blender')
            $fakeDir = Join-Path $cache 'blender-5.2.6-windows-x64'
            New-Item -ItemType Directory -Force -Path $fakeDir | Out-Null
            $fakeExe = Join-Path $fakeDir 'blender.exe'
            Set-Content -LiteralPath $fakeExe -Value 'stub'
            $cands = @(Get-QuickCandidates)
            $cands | Should -Contain $fakeExe
        } finally {
            $env:LOCALAPPDATA = $oldLocal
        }
    }
}

Describe 'WIN-04 staged menu and eevee_hd mode' {
    AfterEach { $script:Keys = $null }
    It 'selects all 5 modes and supports B (Back) at both levels' {
        $probe = [pscustomobject]@{ state = 'none'; estimates = [pscustomobject]@{ draft = 1; turbo = 4; eevee_hd = 12; fast = 20; final = 60 } }
        $script:Keys = '1'
        Select-Mode $probe | Should -Be 'draft'
        $script:Keys = '211'
        Select-Mode $probe | Should -Be 'turbo'
        $script:Keys = '212'
        Select-Mode $probe | Should -Be 'eevee_hd'
        $script:Keys = '221'
        Select-Mode $probe | Should -Be 'fast'
        $script:Keys = '222'
        Select-Mode $probe | Should -Be 'final'
        $script:Keys = '2b1'
        Select-Mode $probe | Should -Be 'draft'
        $script:Keys = '21b22'
        Select-Mode $probe | Should -Be 'final'
        $script:Keys = 'q'
        Select-Mode $probe -AllowQuit | Should -Be 'quit'
    }
}

Describe 'WIN-06 prerequisites check' {
    It 'passes when project/film.json exists and output is writable, fails when missing' {
        $tmpOk = Join-Path $TestDrive 'win06_ok'
        New-Item -ItemType Directory -Force -Path (Join-Path $tmpOk 'project') | Out-Null
        '{}' | Set-Content -LiteralPath (Join-Path $tmpOk 'project/film.json') -Encoding UTF8
        $oldRoot = $Root; $oldOut = $Out
        try {
            $Root = $tmpOk; $Out = Join-Path $tmpOk 'out'
            Test-Prerequisites | Should -Be $true
            Remove-Item -LiteralPath (Join-Path $tmpOk 'project/film.json') -Force
            Test-Prerequisites | Should -Be $false
        } finally {
            $script:Root = $oldRoot; $script:Out = $oldOut
        }
    }
}

Describe 'WIN-09 feedback bundle' {
    It 'creates feedback_for_agent.zip and redacts Windows usernames from render.log' {
        $tmpRoot = Join-Path $TestDrive 'win09_proj'
        $oldRoot = $Root; $oldOut = $Out; $oldId = $script:Id
        try {
            $Root = $tmpRoot
            $Out = Join-Path $tmpRoot 'out'
            $script:Id = 'demo_fb'
            $modeDir = Join-Path $Out 'demo_fb/draft'
            New-Item -ItemType Directory -Force -Path $modeDir | Out-Null
            '{"status":"ok"}' | Set-Content -LiteralPath (Join-Path $modeDir 'job_result.json') -Encoding UTF8
            'Path: C:\Users\AliceSecret\Desktop\ve\render.ps1' | Set-Content -LiteralPath (Join-Path $modeDir 'render.log') -Encoding UTF8
            $zipPath = New-FeedbackBundle 'draft' ([pscustomobject]@{ Version = [version]'5.2.6' }) 'RTX 4070'
            Test-Path -LiteralPath $zipPath | Should -Be $true
            $ext = Join-Path $tmpRoot 'extracted_fb'
            Expand-Archive -LiteralPath $zipPath -DestinationPath $ext -Force
            $logOut = Get-Content -LiteralPath (Join-Path $ext 'render.log') -Raw -Encoding UTF8
            $logOut | Should -Not -Match 'AliceSecret'
            $logOut | Should -Match '<USER>'
        } finally {
            $Root = $oldRoot; $Out = $oldOut; $script:Id = $oldId
        }
    }
}
