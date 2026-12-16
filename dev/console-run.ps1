param([string]$Out = "firefox-console-run.png")

Add-Type -AssemblyName System.Drawing
Add-Type @'
using System;
using System.Runtime.InteropServices;
public class Keys5 {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);
  [DllImport("user32.dll")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
  public const uint UP = 0x0002;
  public static void Combo(byte mod, byte vk) {
    keybd_event(mod, 0, 0, UIntPtr.Zero);
    keybd_event(vk, 0, 0, UIntPtr.Zero);
    keybd_event(vk, 0, UP, UIntPtr.Zero);
    keybd_event(mod, 0, UP, UIntPtr.Zero);
  }
  public static void Key(byte vk) {
    keybd_event(vk, 0, 0, UIntPtr.Zero);
    keybd_event(vk, 0, UP, UIntPtr.Zero);
  }
}
'@

$proc = Get-Process firefox -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if (-not $proc) { Write-Host "no window"; exit 1 }
$h = $proc.MainWindowHandle
[Keys5]::SetForegroundWindow($h) | Out-Null
Start-Sleep -Milliseconds 500
[Keys5]::Combo(0x11, 0x41)      # Ctrl+A (select all in console input)
[Keys5]::Key(0x2E)              # Delete
Start-Sleep -Milliseconds 300
[Keys5]::Combo(0x11, 0x56)      # Ctrl+V
Start-Sleep -Milliseconds 500
[Keys5]::Combo(0x11, 0x0D)      # Ctrl+Enter (run)
Start-Sleep -Seconds 2

$r = New-Object Keys5+RECT
[Keys5]::GetWindowRect($h, [ref]$r) | Out-Null
$w = $r.Right - $r.Left; $hh = $r.Bottom - $r.Top
$bmp = New-Object System.Drawing.Bitmap $w, $hh
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($r.Left, $r.Top, 0, 0, (New-Object System.Drawing.Size $w, $hh))
$path = Join-Path $env:TEMP ("opencode\" + $Out)
$bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Host "saved $path"
