param(
    [string]$RemoteName = "origin",
    [string]$Branch = "main",
    [int]$DebounceSeconds = 30,
    [int]$MaxDebounceWaitSeconds = 90,
    [switch]$IgnoreDebounce
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$GitDir = Join-Path $RepoRoot ".git"
$StateDir = Join-Path $GitDir "certichain-sync"
$LogFile = Join-Path $StateDir "sync.log"
$PauseFlag = Join-Path $StateDir "PAUSED"
$ConflictFlag = Join-Path $StateDir "CONFLICT_PAUSED"

New-Item -ItemType Directory -Force -Path $StateDir | Out-Null

function Write-SyncLog {
    param(
        [string]$Level,
        [string]$Message
    )
    if ((Test-Path $LogFile) -and ((Get-Item $LogFile).Length -gt 5242880)) {
        $Rotated = "$LogFile.1"
        Move-Item -Force -Path $LogFile -Destination $Rotated
    }
    $Timestamp = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss zzz")
    $Line = "[$Timestamp] [$Level] $Message"
    Add-Content -Path $LogFile -Value $Line -Encoding UTF8
    Write-Output $Line
}

function Invoke-Git {
    param([string[]]$GitArgs)
    $quoted = @("-C", "`"$RepoRoot`"")
    foreach ($a in $GitArgs) {
        if ($a -match '[\s"]') {
            $escaped = $a -replace '"', '\"'
            $quoted += "`"$escaped`""
        }
        else {
            $quoted += $a
        }
    }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = "git"
    $psi.Arguments = ($quoted -join " ")
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    [void]$proc.Start()
    $stdoutTask = $proc.StandardOutput.ReadToEndAsync()
    $stderrTask = $proc.StandardError.ReadToEndAsync()
    $proc.WaitForExit()
    $stdOut = $stdoutTask.GetAwaiter().GetResult().Trim()
    $stdErr = $stderrTask.GetAwaiter().GetResult().Trim()
    $combined = (@($stdOut, $stdErr) | Where-Object { -not [string]::IsNullOrWhiteSpace($_) }) -join "`n"
    return [pscustomobject]@{
        ExitCode = $proc.ExitCode
        StdOut   = $stdOut
        StdErr   = $stdErr
        Output   = $combined
    }
}

$MutexName = "Global\CertiChainGitAutoSync"
$CreatedNew = $false
$Mutex = New-Object System.Threading.Mutex($false, $MutexName, [ref]$CreatedNew)
$LockAcquired = $false

try {
    try {
        $LockAcquired = $Mutex.WaitOne(0)
    }
    catch [System.Threading.AbandonedMutexException] {
        $LockAcquired = $true
    }

    if (-not $LockAcquired) {
        Write-SyncLog "INFO" "Skipped: another synchronization process is already active."
        exit 0
    }

    if (Test-Path $PauseFlag) {
        Write-SyncLog "INFO" "Skipped: synchronization is paused ($PauseFlag)."
        exit 0
    }

    if (Test-Path $ConflictFlag) {
        Write-SyncLog "WARN" "Stopped: unresolved merge conflict flag present ($ConflictFlag). Resolve conflicts and run manage_sync.ps1 -Action Resume."
        exit 2
    }

    # Abort immediately if repository is already mid-merge/rebase/conflict
    $Unmerged = Invoke-Git @("diff", "--name-only", "--diff-filter=U")
    if ($Unmerged.ExitCode -eq 0 -and -not [string]::IsNullOrWhiteSpace($Unmerged.StdOut)) {
        Set-Content -Path $ConflictFlag -Value "Unmerged files detected at $(Get-Date -Format o)`n$($Unmerged.StdOut)" -Encoding UTF8
        Write-SyncLog "ERROR" "Merge conflict detected in working tree; synchronization stopped: $($Unmerged.StdOut)"
        exit 2
    }

    # Confirm remote is configured
    $RemoteCheck = Invoke-Git @("remote", "get-url", $RemoteName)
    if ($RemoteCheck.ExitCode -ne 0) {
        Write-SyncLog "WARN" "Remote '$RemoteName' is not configured. Connect GitHub remote before enabling push sync."
        exit 1
    }

    $BranchCheck = Invoke-Git @("rev-parse", "--abbrev-ref", "HEAD")
    $CurrentBranch = $BranchCheck.StdOut.Trim()
    if ($CurrentBranch -ne $Branch) {
        Write-SyncLog "WARN" "Current branch is '$CurrentBranch', expected '$Branch'. Skipping automatic push to prevent syncing wrong branch."
        exit 1
    }

    # Detect uncommitted changes
    $StatusRes = Invoke-Git @("status", "--porcelain=v1", "-uall")
    if ($StatusRes.ExitCode -ne 0) {
        Write-SyncLog "ERROR" "git status failed: $($StatusRes.Output)"
        exit 1
    }

    $StatusLines = @()
    if (-not [string]::IsNullOrWhiteSpace($StatusRes.StdOut)) {
        $StatusLines = @($StatusRes.StdOut -split "`r?`n" | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
    }

    if ($StatusLines.Count -gt 0) {
        # Parse modified paths
        $ChangedPaths = @()
        foreach ($line in $StatusLines) {
            if ($line.Length -lt 4) { continue }
            $rawPath = $line.Substring(3).Trim()
            if ($rawPath -match " -> ") {
                $rawPath = ($rawPath -split " -> ")[-1].Trim()
            }
            $rawPath = $rawPath.Trim('"')
            if (-not [string]::IsNullOrWhiteSpace($rawPath)) {
                $ChangedPaths += $rawPath
            }
        }

        # Debounce wait so active typing is not committed mid-edit
        if (-not $IgnoreDebounce -and $DebounceSeconds -gt 0) {
            $Waited = 0
            while ($true) {
                $NewestUtc = [datetime]::MinValue
                foreach ($rel in $ChangedPaths) {
                    $full = Join-Path $RepoRoot ($rel -replace "/", "\")
                    if (Test-Path -LiteralPath $full) {
                        $wt = (Get-Item -LiteralPath $full).LastWriteTimeUtc
                        if ($wt -gt $NewestUtc) { $NewestUtc = $wt }
                    }
                }
                if ($NewestUtc -eq [datetime]::MinValue) { break }
                $AgeSec = ([datetime]::UtcNow - $NewestUtc).TotalSeconds
                if ($AgeSec -ge $DebounceSeconds) { break }
                if ($Waited -ge $MaxDebounceWaitSeconds) {
                    Write-SyncLog "INFO" "Changes are still active within $DebounceSeconds s debounce window; deferring to next scheduled cycle."
                    exit 0
                }
                $SleepChunk = [Math]::Min(5, [Math]::Ceiling($DebounceSeconds - $AgeSec))
                if ($SleepChunk -lt 1) { $SleepChunk = 1 }
                Start-Sleep -Seconds $SleepChunk
                $Waited += $SleepChunk
                if (Test-Path $PauseFlag) {
                    Write-SyncLog "INFO" "Synchronization paused during debounce wait."
                    exit 0
                }
            }
        }

        # Prohibited path check before staging
        $ForbiddenPathPatterns = @(
            '(^|/)\.env($|\.)',
            '(^|/)environments/\.env',
            '\.(dump|bak|sqlite|db|pem|key|p12|pfx|zip|xlsx|xls)$',
            '(^|/)(storage|backups|uploads|quarantine|node_modules|\.venv|venv)/',
            '(^|/)anvil-state.*\.json$',
            '\.state\.json$'
        )
        foreach ($rel in $ChangedPaths) {
            $norm = ($rel -replace "\\", "/")
            $isExample = ($norm -match '\.example$')
            $isDocPdf = ($norm -match '^documentation/[^/]+\.pdf$')
            if ($norm -match '\.pdf$' -and -not $isDocPdf) {
                Write-SyncLog "ERROR" "Blocked synchronization: private PDF path detected '$norm'."
                exit 3
            }
            if (-not $isExample) {
                foreach ($pat in $ForbiddenPathPatterns) {
                    if ($norm -match $pat) {
                        Write-SyncLog "ERROR" "Blocked synchronization: sensitive/excluded path detected '$norm' matching '$pat'."
                        exit 3
                    }
                }
            }
        }

        # Stage permitted files cleanly, then run content secret check against staged diff
        $AddRes = Invoke-Git @("add", "--all")
        if ($AddRes.ExitCode -ne 0) {
            Write-SyncLog "ERROR" "git add failed: $($AddRes.Output)"
            exit 1
        }

        $CachedDiffCheck = Invoke-Git @("diff", "--cached", "--quiet")
        if ($CachedDiffCheck.ExitCode -ne 0) {
            $StagedFiles = @((Invoke-Git @("diff", "--cached", "--name-only")).StdOut -split "`r?`n" | Where-Object { $_ })
            $StagedDiff = (Invoke-Git @("diff", "--cached", "--unified=0", "--", ".")).StdOut

            $SecretPatterns = @(
                @{ Name = "AWS Access Key"; Regex = 'AKIA[0-9A-Z]{16}' },
                @{ Name = "GitHub Token"; Regex = '(ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,}' },
                @{ Name = "Private Key Header"; Regex = '-----BEGIN (RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----' },
                @{ Name = "Live Signer/Deployer Hex Key"; Regex = '(ADMIN_SIGNER_PRIVATE_KEY|DEPLOYER_PRIVATE_KEY)\s*=\s*(0x)?[0-9a-fA-F]{64}' },
                @{ Name = "Slack/Stripe Secret"; Regex = '(xox[baprs]-[0-9A-Za-z-]{10,}|sk_live_[0-9A-Za-z]{16,})' },
                @{ Name = "Literal Non-Placeholder Env Secret"; Regex = '(POSTGRES_PASSWORD|SECRET_KEY|MFA_ENCRYPTION_KEY|SMTP_PASSWORD)\s*=\s*(?!replace-|change-this|<|\$\{)[^\s"'']{12,}' }
            )

            $currentFile = ""
            foreach ($line in ($StagedDiff -split "`r?`n")) {
                if ($line -match '^\+\+\+ b/(.+)$') {
                    $currentFile = $Matches[1]
                    continue
                }
                if ($line -notmatch '^\+[^+]') { continue }
                $content = $line.Substring(1)
                $isExample = ($currentFile -match '\.example$')
                foreach ($sp in $SecretPatterns) {
                    if ($isExample -and $sp.Name -eq "Literal Non-Placeholder Env Secret") { continue }
                    if ($content -match $sp.Regex) {
                        Invoke-Git @("reset") | Out-Null
                        Write-SyncLog "ERROR" "SECRET SCAN FAILED ($($sp.Name)) in '$currentFile': unstaged changes and aborted synchronization."
                        exit 3
                    }
                }
            }

            # Re-verify no empty commit before committing
            $SummaryNames = ($StagedFiles | Select-Object -First 3) -join ", "
            if ($StagedFiles.Count -gt 3) {
                $SummaryNames = "$SummaryNames (+$($StagedFiles.Count - 3) more)"
            }
            $CommitMsg = "chore(sync): auto-sync $($StagedFiles.Count) file(s) - $SummaryNames"
            $CommitRes = Invoke-Git @("commit", "-m", $CommitMsg)
            if ($CommitRes.ExitCode -ne 0) {
                Write-SyncLog "ERROR" "git commit failed: $($CommitRes.Output)"
                exit 1
            }
            $ShortSha = (Invoke-Git @("rev-parse", "--short", "HEAD")).StdOut.Trim()
            Write-SyncLog "INFO" "Created local commit $ShortSha : $CommitMsg"
        }
    }

    # Check whether local HEAD is ahead of remote tracking or remote has changes
    $FetchRes = Invoke-Git @("fetch", $RemoteName, $Branch)
    if ($FetchRes.ExitCode -ne 0) {
        Write-SyncLog "WARN" "Remote '$RemoteName/$Branch' unreachable (offline or auth issue): $($FetchRes.Output). Safe retry scheduled on next run."
        exit 0
    }

    $CountsRes = Invoke-Git @("rev-list", "--left-right", "--count", "HEAD...$RemoteName/$Branch")
    if ($CountsRes.ExitCode -ne 0) {
        Write-SyncLog "WARN" "Unable to compare HEAD vs $RemoteName/${Branch}: $($CountsRes.Output)"
        exit 1
    }

    $Parts = ($CountsRes.StdOut.Trim() -split "\s+")
    $Ahead = [int]$Parts[0]
    $Behind = [int]$Parts[1]

    if ($Ahead -eq 0 -and $Behind -eq 0) {
        Write-SyncLog "INFO" "No local or remote changes to synchronize."
        exit 0
    }

    if ($Behind -gt 0) {
        Write-SyncLog "INFO" "Remote '$RemoteName/$Branch' is ahead by $Behind commit(s); performing safe non-force merge."
        $MergeRes = Invoke-Git @("merge", "--no-edit", "$RemoteName/$Branch")
        if ($MergeRes.ExitCode -ne 0) {
            Invoke-Git @("merge", "--abort") | Out-Null
            Set-Content -Path $ConflictFlag -Value "Merge conflict while pulling $RemoteName/$Branch at $(Get-Date -Format o)`n$($MergeRes.Output)" -Encoding UTF8
            Write-SyncLog "ERROR" "CONFLICT DETECTED pulling $RemoteName/$Branch; merge aborted and automatic sync paused. Details: $($MergeRes.Output)"
            exit 2
        }
        $CountsAfter = (Invoke-Git @("rev-list", "--left-right", "--count", "HEAD...$RemoteName/$Branch")).StdOut.Trim() -split "\s+"
        $Ahead = [int]$CountsAfter[0]
    }

    if ($Ahead -gt 0) {
        $PushRes = Invoke-Git @("push", $RemoteName, $Branch)
        if ($PushRes.ExitCode -ne 0) {
            Write-SyncLog "WARN" "Push to $RemoteName/$Branch deferred (network/remote rejected without force-push): $($PushRes.Output)"
            exit 1
        }
        $HeadSha = (Invoke-Git @("rev-parse", "--short", "HEAD")).StdOut.Trim()
        Write-SyncLog "INFO" "Synchronized $Ahead commit(s) cleanly to $RemoteName/$Branch at HEAD $HeadSha."
    }
    else {
        Write-SyncLog "INFO" "Fast-forwarded/merged remote updates cleanly; working tree up to date."
    }
}
finally {
    if ($LockAcquired) {
        $Mutex.ReleaseMutex()
    }
    $Mutex.Dispose()
}
