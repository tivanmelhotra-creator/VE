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
