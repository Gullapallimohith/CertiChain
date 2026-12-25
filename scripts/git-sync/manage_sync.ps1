param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("Install", "Pause", "Resume", "Uninstall", "Status", "RunNow")]
    [string]$Action,
    [int]$IntervalMinutes = 5,
    [int]$DebounceSeconds = 30
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$TaskName = "CertiChain-GitHub-AutoSync"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$AutoSyncScript = Join-Path $PSScriptRoot "auto_sync.ps1"
$StateDir = Join-Path $RepoRoot ".git\certichain-sync"
$PauseFlag = Join-Path $StateDir "PAUSED"
$ConflictFlag = Join-Path $StateDir "CONFLICT_PAUSED"
$LogFile = Join-Path $StateDir "sync.log"

New-Item -ItemType Directory -Force -Path $StateDir | Out-Null

switch ($Action) {
    "Install" {
        $psExe = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
        $arg = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$AutoSyncScript`" -DebounceSeconds $DebounceSeconds"
        $taskAction = New-ScheduledTaskAction -Execute $psExe -Argument $arg -WorkingDirectory $RepoRoot

        $currentUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
        $triggerLogon = New-ScheduledTaskTrigger -AtLogOn -User $currentUser
        $triggerRepeat = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
            -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes) `
            -RepetitionDuration (New-TimeSpan -Days 3650)

        $settings = New-ScheduledTaskSettingsSet `
            -AllowStartIfOnBatteries `
            -DontStopIfGoingOnBatteries `
            -StartWhenAvailable `
            -MultipleInstances IgnoreNew `
            -ExecutionTimeLimit (New-TimeSpan -Minutes 4)

        $principal = New-ScheduledTaskPrincipal -UserId $currentUser -LogonType Interactive -RunLevel Limited

        Register-ScheduledTask -TaskName $TaskName `
            -Action $taskAction `
            -Trigger @($triggerLogon, $triggerRepeat) `
            -Settings $settings `
            -Principal $principal `
            -Description "Automatic safe Git synchronization for CertiChain every $IntervalMinutes minutes and at Windows logon." `
            -Force | Out-Null

        Remove-Item -Force -ErrorAction SilentlyContinue $PauseFlag
        Write-Output "Scheduled task '$TaskName' registered (every $IntervalMinutes min + AtLogOn, debounce=${DebounceSeconds}s)."
    }

    "Pause" {
        Set-Content -Path $PauseFlag -Value "Paused manually by $env:USERNAME at $(Get-Date -Format o)" -Encoding UTF8
        $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        if ($null -ne $task) {
            Disable-ScheduledTask -TaskName $TaskName | Out-Null
        }
        Write-Output "CertiChain automatic Git synchronization PAUSED."
    }

    "Resume" {
        $unmerged = (& git -C $RepoRoot diff --name-only --diff-filter=U | Out-String).Trim()
        if (-not [string]::IsNullOrWhiteSpace($unmerged)) {
            Write-Error "Cannot resume while unmerged conflict files remain:`n$unmerged"
            exit 2
        }
        Remove-Item -Force -ErrorAction SilentlyContinue $PauseFlag
        Remove-Item -Force -ErrorAction SilentlyContinue $ConflictFlag
        $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        if ($null -ne $task) {
            Enable-ScheduledTask -TaskName $TaskName | Out-Null
        }
        Write-Output "CertiChain automatic Git synchronization RESUMED."
    }

    "Uninstall" {
        $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        if ($null -ne $task) {
            Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
            Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
            Write-Output "Scheduled task '$TaskName' removed."
        }
        else {
            Write-Output "Scheduled task '$TaskName' was not registered."
        }
    }

    "RunNow" {
        & $AutoSyncScript -DebounceSeconds $DebounceSeconds
    }

    "Status" {
        $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        $info = if ($null -ne $task) { Get-ScheduledTaskInfo -TaskName $TaskName } else { $null }
        $syncIntervalDisplay = "NotConfigured"
        $logonConfigured = $false
        if ($null -ne $task) {
            foreach ($tr in $task.Triggers) {
                if ($tr.CimClass.CimClassName -eq "MSFT_TaskLogonTrigger" -and $tr.Enabled) {
                    $logonConfigured = $true
                }
                if ($tr.PSObject.Properties["Repetition"] -and $null -ne $tr.Repetition -and -not [string]::IsNullOrWhiteSpace($tr.Repetition.Interval)) {
                    $span = [System.Xml.XmlConvert]::ToTimeSpan($tr.Repetition.Interval)
                    if ($span.TotalMinutes -ge 1) {
                        $mins = [int][Math]::Round($span.TotalMinutes)
                        $syncIntervalDisplay = if ($mins -eq 1) { "1 minute" } else { "$mins minutes" }
                    }
                    else {
                        $syncIntervalDisplay = "$([int]$span.TotalSeconds) seconds"
                    }
                }
            }
        }
        [pscustomobject]@{
            TaskRegistered = ($null -ne $task)
            TaskState      = if ($null -ne $task) { [string]$task.State } else { "NotInstalled" }
            LastRunTime    = if ($null -ne $info) { $info.LastRunTime } else { $null }
            NextRunTime    = if ($null -ne $info) { $info.NextRunTime } else { $null }
            Paused         = (Test-Path $PauseFlag)
            ConflictPaused = (Test-Path $ConflictFlag)
            SyncInterval   = $syncIntervalDisplay
            AtLogOnTrigger = $logonConfigured
            LogPath        = $LogFile
        } | Format-List
        if (Test-Path $LogFile) {
            Write-Output "--- Last 10 Sync Log Lines ---"
            Get-Content -Path $LogFile -Tail 10
        }
    }
}
