# Run in an elevated PowerShell session on an isolated development Windows installation.
# Run only after reviewing paths, local group membership and executable publisher provenance.
[CmdletBinding(SupportsShouldProcess=$true)]
param([Parameter(Mandatory=$true)][ValidateNotNullOrEmpty()][string]$DeveloperAccount,
      [Parameter(Mandatory=$true)][ValidateNotNullOrEmpty()][string]$PublishedAppDirectory)
$ErrorActionPreference='Stop'
$install=Join-Path $env:ProgramFiles 'NaimeshTally\DevelopmentAdmin'
$data=Join-Path $env:ProgramData 'NaimeshTally\DevelopmentAdmin'
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Administrator elevation required' }
if (-not (Test-Path -LiteralPath (Join-Path $PublishedAppDirectory 'NaimeshTally.DevelopmentAdmin.App.exe'))) { throw 'Published app missing; build and verify before provisioning' }
if (-not (Get-LocalGroup -Name 'NaimeshTallyDevelopers' -ErrorAction SilentlyContinue)) {
 if ($PSCmdlet.ShouldProcess('NaimeshTallyDevelopers','Create local group')) { New-LocalGroup -Name 'NaimeshTallyDevelopers' -Description 'Approved isolated development administrators' | Out-Null }
}
if ($PSCmdlet.ShouldProcess($DeveloperAccount,'Grant local development group membership')) { Add-LocalGroupMember -Group 'NaimeshTallyDevelopers' -Member $DeveloperAccount }
if ($PSCmdlet.ShouldProcess($install,'Create protected development installation')) {
 New-Item -ItemType Directory -Force -Path $install | Out-Null
 Copy-Item -Path (Join-Path $PublishedAppDirectory '*') -Destination $install -Recurse -Force
 $marker=@{ Schema=1; InstallationId=[guid]::NewGuid().ToString(); Purpose='NaimeshTally isolated development administration' } | ConvertTo-Json -Compress
 Set-Content -LiteralPath (Join-Path $install 'development-installation.json') -Value $marker -Encoding utf8
 icacls $install /inheritance:r /grant:r 'SYSTEM:(OI)(CI)F' 'Administrators:(OI)(CI)F' 'Users:(OI)(CI)RX' | Out-Null
}
if ($PSCmdlet.ShouldProcess($data,'Create isolated admin-only data storage')) {
 New-Item -ItemType Directory -Force -Path $data | Out-Null
 icacls $data /inheritance:r /grant:r 'SYSTEM:(OI)(CI)F' 'Administrators:(OI)(CI)F' | Out-Null
}
Write-Host 'Review local group, installation ACLs and data ACLs. Sign out and sign back in before launching the elevated development app.'
