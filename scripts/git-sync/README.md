# CertiChain Automatic GitHub Synchronization (Windows)

This utility synchronizes permitted source and documentation updates from `c:\All Files\Personal\CertiChain` to `origin/main` using Windows Task Scheduler and PowerShell.

## Safety Controls Built Into `auto_sync.ps1`
1. **Single-Instance Concurrency Lock:** Named mutex `Global\CertiChainGitAutoSync` prevents overlapping runs.
2. **Configurable Debounce (`-DebounceSeconds 30`):** Waits until recent edits settle before committing, avoiding half-typed keystroke commits.
3. **Secret & Prohibited-File Gate:** Refuses to stage or commit `.env`, `.env.*` (outside `*.example`), database backups (`*.dump`, `*.sqlite`), private PDFs (outside `documentation/*.pdf`), private keys, `node_modules/`, `.venv/`, or diff lines containing live secrets/tokens/keys.
4. **No Empty Commits:** Skips committing cleanly when `git status` shows no permitted changes.
5. **Safe Conflict Handling (No Force-Push):** Fetches `origin/main` before pushing, performs a non-force merge if behind, aborts and writes `.git/certichain-sync/CONFLICT_PAUSED` on merge conflicts, and retries safely when internet connectivity returns.
6. **Private Local Logs & Pause State:** Stored inside `.git/certichain-sync/` (`sync.log`, `PAUSED`, `CONFLICT_PAUSED`), never uploaded to GitHub.

## Management Commands

```powershell
# Register 5-minute + Windows logon scheduled task
powershell -ExecutionPolicy Bypass -File scripts/git-sync/manage_sync.ps1 -Action Install

# Pause automatic synchronization
powershell -ExecutionPolicy Bypass -File scripts/git-sync/manage_sync.ps1 -Action Pause

# Resume automatic synchronization
powershell -ExecutionPolicy Bypass -File scripts/git-sync/manage_sync.ps1 -Action Resume

# Check status and recent log lines
powershell -ExecutionPolicy Bypass -File scripts/git-sync/manage_sync.ps1 -Action Status

# Run one immediate synchronization check
powershell -ExecutionPolicy Bypass -File scripts/git-sync/manage_sync.ps1 -Action RunNow

# Completely remove scheduled task
powershell -ExecutionPolicy Bypass -File scripts/git-sync/manage_sync.ps1 -Action Uninstall
```

## Sync Verification Note
- Connected Remote: `https://github.com/Gullapallimohith/CertiChain.git` (`main` branch)
- Trigger Schedule: Every `5` minutes and at Windows user logon (`CertiChain-GitHub-AutoSync`)
- Task Recovery Verified: Restored and tested automated non-force Task Scheduler synchronization (`2026-12-25`)

