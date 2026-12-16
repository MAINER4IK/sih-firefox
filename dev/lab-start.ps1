# Start / restart the SDA dev lab.
#  * a dedicated Firefox Nightly profile (kept across restarts, so SDA data and
#    the Steam login survive),
#  * the SIH build installed as a normal app-profile add-on,
#  * WebDriver BiDi on 9222 + a single-session daemon (dev/bidi-daemon.mjs).
#    powershell -File dev\lab-start.ps1 [-Source firefox-ext] [-Firefox <path>] [-Reset]
param(
  [string]$Source = "",
  [int]$Port = 9333,
  [string]$Profile = "$env:LOCALAPPDATA\Temp\opencode\sih-lab\profile",
  [string]$Firefox = "",
  [switch]$Reset
)
$ErrorActionPreference = "Stop"
$root  = Split-Path -Parent $PSScriptRoot
$lab   = Join-Path $env:LOCALAPPDATA "Temp\opencode\sih-lab"
$uuidFile = Join-Path $lab "uuid.txt"
New-Item -ItemType Directory -Force -Path $lab, $Profile, (Join-Path $Profile "extensions") | Out-Null

# Unsigned XPIs need an unbranded build (Nightly / Developer Edition / ESR).
# Prefer the local nightly unpacked under the temp dir, then the installed one.
$candidates = @(
  $Firefox,
  (Join-Path $env:LOCALAPPDATA "Temp\opencode\ffn\firefox\firefox.exe"),
  (Join-Path $env:LOCALAPPDATA "Temp\opencode\nightly\firefox\firefox.exe"),
  "C:\Program Files\Mozilla Firefox\firefox.exe",
  "C:\Program Files (x86)\Mozilla Firefox\firefox.exe"
) | Where-Object { $_ -and (Test-Path $_) }
if (-not $candidates) { throw "firefox.exe not found; pass -Firefox <path> or unpack a Nightly under $env:LOCALAPPDATA\Temp\opencode" }
$exe = $candidates | Select-Object -First 1

Get-Process firefox -ErrorAction SilentlyContinue | Stop-Process -Force
Get-CimInstance Win32_Process -Filter "Name='node.exe'" |
  Where-Object { $_.CommandLine -like '*bidi-daemon*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2

if ($Reset) {
  Get-ChildItem $Profile -Force | Where-Object { $_.Name -ne 'extensions' } | Remove-Item -Recurse -Force
  Remove-Item $uuidFile -Force -ErrorAction SilentlyContinue
}

# profile prefs (idempotent)
$prefsPath = Join-Path $Profile "user.js"
$prefs = @(
  'user_pref("xpinstall.signatures.required", false);',
  'user_pref("extensions.autoDisableScopes", 0);',
  'user_pref("extensions.enabledScopes", 15);',
  'user_pref("devtools.console.stdout.chrome", true);',
  'user_pref("devtools.console.stdout.content", true);',
  'user_pref("browser.dom.window.dump.enabled", true);',
  'user_pref("browser.shell.checkDefaultBrowser", false);',
  'user_pref("browser.aboutwelcome.enabled", false);',
  'user_pref("toolkit.telemetry.enabled", false);',
  'user_pref("datareporting.policy.dataSubmissionEnabled", false);',
  'user_pref("toolkit.telemetry.server", "data:,");',
  'user_pref("browser.startup.homepage", "about:blank");',
  'user_pref("browser.startup.page", 0);'
)
Set-Content -Path $prefsPath -Value $prefs -Encoding UTF8

# reinstall the build
if ($Source) {
  $xpi = Join-Path $Profile "extensions\sih@steaminventoryhelper.firefox.xpi"
  Remove-Item $xpi -Force -ErrorAction SilentlyContinue
  & python (Join-Path $root "dev\mkxpi.py") (Resolve-Path $Source) $xpi
  # the add-on registry must not remember the previous package as disabled
  Get-ChildItem $Profile -Filter "extensions.json*" | Remove-Item -Force -ErrorAction SilentlyContinue
  Remove-Item (Join-Path $Profile "addonStartup.json.lz4") -Force -ErrorAction SilentlyContinue
}

$uuid = if (Test-Path $uuidFile) { (Get-Content $uuidFile -Raw).Trim() } else { "" }
$url  = if ($uuid) { "moz-extension://$uuid/html/tradeoffers.html" } else { "" }

function Start-Firefox([string]$startUrl) {
  $env:MOZ_REMOTE_ALLOW_SYSTEM_ACCESS = "1"
  $args = @('-no-remote','-profile',$Profile,"-remote-debugging-port","$Port")
  if ($startUrl) { $args += @('-new-tab', $startUrl) }
  Start-Process -FilePath $exe -ArgumentList $args -PassThru `
    -RedirectStandardOutput (Join-Path $lab "stdout.log") `
    -RedirectStandardError  (Join-Path $lab "stderr.log")
}

Start-Firefox $url
Write-Output "firefox started (url: $(if ($url) { $url } else { 'none, discovering uuid' }))"

# A freshly written XPI is registered on the first boot only; the moz-extension
# page is not resolvable yet, so boot once more after an install.
if ($Source) {
  Start-Sleep -Seconds 9
  Get-Process firefox -ErrorAction SilentlyContinue | Stop-Process -Force
  Start-Sleep -Seconds 2
  Start-Firefox $url
  Write-Output "restarted after install"
}

$deadline = (Get-Date).AddSeconds(60)
do {
  Start-Sleep -Milliseconds 700
  try { $null = Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$Port/" -TimeoutSec 2; break } catch {}
} while ((Get-Date) -lt $deadline)

if (-not $uuid) {
  # first boot: the add-on gets its own uuid, grab it and relaunch on the popup
  $deadline = (Get-Date).AddSeconds(30)
  do {
    Start-Sleep -Milliseconds 700
    if (Test-Path (Join-Path $Profile "prefs.js")) {
      $raw = Get-Content (Join-Path $Profile "prefs.js") -Raw
      $m = [regex]::Match($raw, 'sih@steaminventoryhelper\.firefox\\?"\s*:\s*\\?"([0-9a-f\-]{36})')
      if ($m.Success) { $uuid = $m.Groups[1].Value; break }
    }
  } while ((Get-Date) -lt $deadline)
  if ($uuid) {
    Set-Content -Path $uuidFile -Value $uuid -NoNewline
    Write-Output "uuid=$uuid, relaunching popup"
    Get-Process firefox -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 2
    Start-Firefox "moz-extension://$uuid/html/tradeoffers.html"
    Start-Sleep -Seconds 8
  } else {
    Write-Output "uuid NOT FOUND"
  }
}

Start-Process -FilePath (Get-Command node).Source -ArgumentList (Join-Path $root "dev\bidi-daemon.mjs") `
  -WorkingDirectory $root -WindowStyle Hidden `
  -RedirectStandardOutput (Join-Path $lab "daemon.log") -RedirectStandardError (Join-Path $lab "daemon.err")
$ready = Join-Path $root "dev\bidi-ready"
Remove-Item $ready -Force -ErrorAction SilentlyContinue
$deadline = (Get-Date).AddSeconds(25)
do { Start-Sleep -Milliseconds 400 } while (-not (Test-Path $ready) -and (Get-Date) -lt $deadline)
Write-Output ("daemon ready: " + (Test-Path $ready))
