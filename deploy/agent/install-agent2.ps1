# Install Zabbix agent2 7.0 on Windows as an ACTIVE-ONLY agent with PSK encryption.
# Run in an elevated PowerShell. The MSI is downloaded from https://www.zabbix.com/download_agents
# (Windows, amd64, OpenSSL, MSI) - set $Msi to the downloaded file.
#   .\install-agent2.ps1 -HostName "app-01" -Proxy "203.0.113.10:10051" -Psk "<PSK>" -Msi "C:\temp\zabbix_agent2-7.0.x-windows-amd64-openssl.msi"
param(
  [Parameter(Mandatory)][string]$HostName,
  [Parameter(Mandatory)][string]$Proxy,
  [Parameter(Mandatory)][ValidateLength(32, 512)][string]$Psk,
  [Parameter(Mandatory)][string]$Msi
)
$ErrorActionPreference = 'Stop'
$dir = 'C:\Program Files\Zabbix Agent 2'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$pskFile = Join-Path $dir 'agent.psk'
# Create the file empty, restrict it, and only then write the secret into it.
# Well-known SIDs (SYSTEM, Administrators) work on every Windows language.
New-Item -ItemType File -Force -Path $pskFile | Out-Null
& icacls.exe $pskFile /inheritance:r /grant:r '*S-1-5-18:(R)' '*S-1-5-32-544:(F)' | Out-Null
if ($LASTEXITCODE -ne 0) {
  Remove-Item -Force $pskFile -ErrorAction SilentlyContinue
  throw "icacls failed ($LASTEXITCODE): PSK file not created"
}
Set-Content -Path $pskFile -Value $Psk -NoNewline -Encoding ascii

$msiArgs = @('/i', "`"$Msi`"", '/qn',
  "SERVERACTIVE=$Proxy", "HOSTNAME=$HostName",
  'TLSCONNECT=psk', 'TLSACCEPT=psk', "TLSPSKIDENTITY=psk-$HostName", "TLSPSKFILE=`"$pskFile`"",
  'ENABLEPATH=1')
$p = Start-Process msiexec.exe -ArgumentList $msiArgs -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "msiexec failed: $($p.ExitCode)" }

# Active-only: make sure no Server= line is left, so the agent accepts no incoming checks
$conf = Join-Path $dir 'zabbix_agent2.conf'
if (Test-Path $conf) {
  (Get-Content $conf) -replace '^Server=.*', '# Server= (unset: active-only agent)' | Set-Content $conf -Encoding ascii
  Restart-Service 'Zabbix Agent 2'
}
Start-Sleep 3
Get-Service 'Zabbix Agent 2' | Select-Object Name, Status
Get-Content (Join-Path $dir 'zabbix_agent2.log') -Tail 10 -ErrorAction SilentlyContinue
