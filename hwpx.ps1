# Runs hwpx.mjs. If this PC has no Node.js 22+, downloads a private copy first (no admin rights needed).
#   powershell -ExecutionPolicy Bypass -File hwpx.ps1 <command> ...
# ASCII only: Windows PowerShell 5.1 misreads UTF-8 scripts without a BOM.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Version = 'v22.23.4'
$Sha256 = 'cbc74b5e0982c9dbb41525fd8fb5dcd32fbee237863f7829072f4639a1ce5f20'   # from nodejs.org SHASUMS256.txt
$Cache = Join-Path $env:USERPROFILE '.cache\hwpx-skill'
$Private = Join-Path $Cache 'node\node.exe'

function Find-Node {
  foreach ($c in @(Get-Command node -CommandType Application -All -ErrorAction SilentlyContinue)) {
    if ([IO.Path]::GetExtension($c.Source) -ne '.exe') { continue }
    try { $major = [int]((& $c.Source --version).TrimStart('v').Split('.')[0]) } catch { continue }
    if ($major -ge 22) { return $c.Source }
  }
  if (Test-Path -LiteralPath $Private) { return $Private }
  return $null
}

function Stop-ForSandbox {
  [Console]::Error.WriteLine('INSTALL NEEDED: Node.js is missing and the Codex sandbox blocks downloads. This is not a network problem.')
  [Console]::Error.WriteLine('NEXT STEP: run the SAME command again now with escalated permissions (outside the sandbox). The user only has to approve it. Do not give up and do not ask for another file format. This is needed only once.')
  exit 1
}

function Install-Node {
  # The sandbox account of Codex has no TLS credentials, so every Windows download fails there
  if ([Environment]::UserName -like 'CodexSandbox*') { Stop-ForSandbox }
  [Console]::Error.WriteLine("Node.js 22+ was not found. Downloading a private copy (about 35 MB) to $Cache ...")
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  $name = "node-$Version-win-x64"
  $work = Join-Path $Cache "node.tmp$PID"
  $zip = Join-Path $work 'node.zip'
  try {
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    Invoke-WebRequest -UseBasicParsing -Uri "https://nodejs.org/dist/$Version/$name.zip" -OutFile $zip
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $Sha256) { throw 'SHA-256 of the download does not match.' }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::ExtractToDirectory($zip, $work)
    $target = Join-Path $Cache 'node'
    if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Recurse -Force }
    Move-Item -LiteralPath (Join-Path $work $name) -Destination $target
  } catch {
    [Console]::Error.WriteLine("INSTALL FAILED: $($_.Exception.Message)")
    [Console]::Error.WriteLine('NEXT STEP: in a sandbox, run the SAME command again with escalated permissions (outside the sandbox). Otherwise check that https://nodejs.org opens, then run the same command again.')
    exit 1
  } finally {
    if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue }
  }
}

$node = Find-Node
if (-not $node) { Install-Node; $node = $Private }
$env:HWPX_SELF = "powershell -ExecutionPolicy Bypass -File `"$PSCommandPath`""
& $node (Join-Path $PSScriptRoot 'hwpx.mjs') @args
exit $LASTEXITCODE
