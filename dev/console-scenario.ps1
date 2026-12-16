param([string]$Scenario = "setup", [string]$Uuid = "")

$ErrorActionPreference = "Stop"
$base = Join-Path $env:TEMP "opencode\sih-console2"
$prof = Join-Path $base "profile"
$exe = "C:\Users\MAINER4IK\AppData\Local\Temp\opencode\ffn\firefox\firefox.exe"

function Stop-FirefoxNow($proc) {
  if ($proc -and -not $proc.HasExited) {
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
  }
  Start-Sleep -Seconds 2
}

switch ($Scenario) {
  "setup" {
    Remove-Item $base -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Path (Join-Path $prof "extensions") -Force | Out-Null
    Copy-Item "artifacts\steam_inventory_helper-2.15.0.xpi" (Join-Path $prof "extensions\sih@steaminventoryhelper.firefox.xpi")
    $prefs = @(
      'user_pref("xpinstall.signatures.required", false);',
      'user_pref("extensions.autoDisableScopes", 0);',
      'user_pref("devtools.console.stdout.chrome", true);',
      'user_pref("devtools.console.stdout.content", true);',
      'user_pref("browser.shell.checkDefaultBrowser", false);',
      'user_pref("browser.aboutwelcome.enabled", false);',
      'user_pref("toolkit.telemetry.enabled", false);',
      'user_pref("datareporting.policy.dataSubmissionEnabled", false);',
      'user_pref("toolkit.telemetry.server", "data:,");'
    )
    Set-Content -Path (Join-Path $prof "prefs.js") -Value $prefs -Encoding UTF8
    "profile ready"
  }
  "uuid" {
    $p = Start-Process -FilePath $exe -ArgumentList @('-no-remote', '-headless', '-profile', $prof) `
      -RedirectStandardOutput (Join-Path $base "boot.log") -RedirectStandardError (Join-Path $base "boot.err") -PassThru
    Start-Sleep -Seconds 10
    Stop-FirefoxNow $p
    $raw = Get-Content (Join-Path $prof "prefs.js") -Raw
    $m = [regex]::Match($raw, 'sih@steaminventoryhelper\.firefox[^0-9a-f]+([0-9a-f\-]{36})')
    if ($m.Success) { $m.Groups[1].Value } else { "UUID NOT FOUND" }
  }
  default {
    $url = switch ($Scenario) {
      "steam"   { "https://steamcommunity.com/" }
      "options" { "moz-extension://$Uuid/dist/index.html" }
      "popup"   { "moz-extension://$Uuid/html/tradeoffers.html" }
      "addons"  { "about:addons" }
    }
    $log = Join-Path $base "console-$Scenario.log"
    $p = Start-Process -FilePath $exe -ArgumentList @('-no-remote', '-headless', '-profile', $prof, '-new-tab', $url) `
      -RedirectStandardOutput $log -RedirectStandardError (Join-Path $base "stderr-$Scenario.log") -PassThru
    Start-Sleep -Seconds 22
    Stop-FirefoxNow $p
    "done: $log"
  }
}
