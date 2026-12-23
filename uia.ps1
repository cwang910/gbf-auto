param([string]$Action = "text", [string]$OutFile = "", [long]$Hwnd = 0)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
if ($Hwnd -ne 0) {
  $el = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$Hwnd)
} else {
  $p = Get-Process chrome -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -like "*グランブルー*" } | Select-Object -First 1
  if (-not $p) { if ($OutFile) { [System.IO.File]::WriteAllText($OutFile, "NO_WINDOW", (New-Object System.Text.UTF8Encoding($false))) }; exit 1 }
  $el = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$p.MainWindowHandle)
}
if ($Action -eq "text") {
  $ErrorActionPreference = "Stop"
  $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Document)
  $doc = $el.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
  if (-not $doc) { exit 1 }
  $tp = $doc.GetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern)
  $txt = $tp.DocumentRange.GetText(-1)
  if ($OutFile) {
    [System.IO.File]::WriteAllText($OutFile, $txt, (New-Object System.Text.UTF8Encoding($false)))
  } else {
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
    [Console]::Write($txt)
  }
  exit 0
}
if ($Action -eq "layout") {
  if (-not $OutFile) { Write-Output "NO_OUTFILE"; exit 1 }
  $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Document)
  $doc = $el.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
  if (-not $doc) { [System.IO.File]::WriteAllText($OutFile, "", (New-Object System.Text.UTF8Encoding($false))); exit 1 }
  $all = $doc.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
  $rows = @()
  foreach ($e in $all) {
    try {
      $n = $e.Current.Name
      if ($n -match '^\d{2}:\d{2}:\d{2}$') {
        $r = $e.Current.BoundingRectangle
        if (-not $r.IsEmpty) {
          $rows += ("{0}`t{1}" -f [int][math]::Round($r.Top), $n)
        }
      }
    } catch {}
  }
  [System.IO.File]::WriteAllText($OutFile, ($rows -join "`n"), (New-Object System.Text.UTF8Encoding($false)))
  exit 0
}
if ($Action -eq "bookmark") {
  $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, "本")
  $all = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
  foreach ($b in $all) {
    try {
      if ($b.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button) {
        $ip = $b.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
        $ip.Invoke()
        Write-Output "BOOKMARK_INVOKED"
        exit 0
      }
    } catch {}
  }
  Write-Output "BOOKMARK_NOT_FOUND"
  exit 1
}
if ($Action -eq "clickname") {
  # $OutFile 當作要撳嘅 Button 名
  $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, $OutFile)
  $all = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
  foreach ($b in $all) {
    try {
      if ($b.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button) {
        $ip = $b.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
        $ip.Invoke()
        Write-Output "CLICKED $OutFile"
        exit 0
      }
    } catch {}
  }
  Write-Output "NAME_NOT_FOUND $OutFile"
  exit 1
}
