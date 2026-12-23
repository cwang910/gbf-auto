param([Parameter(Mandatory=$true)][long]$Hwnd, [switch]$SieteRows)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$AE = [System.Windows.Automation.AutomationElement]
$CT = [System.Windows.Automation.ControlType]
$desc = [System.Windows.Automation.TreeScope]::Descendants
function Where-Property($prop, $value) {
    return [System.Windows.Automation.PropertyCondition]::new($prop, $value)
}
try {
    if ($Hwnd -eq 0) {exit 10}
    $root = $AE::FromHandle([IntPtr]$Hwnd)
    if (-not $root -or $root.Current.ClassName -ne 'Chrome_WidgetWin_1') {exit 11}
    $docs = $root.FindAll($desc, (Where-Property $AE::ControlTypeProperty $CT::Document))
    $visible = @($docs | Where-Object {-not $_.Current.IsOffscreen})
    if ($visible.Count -ne 1) {exit 12}
    $doc = $visible[0]
    $source = ''
    try {
        $source = $doc.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
    } catch {}
    # Some Chrome versions expose the URL only on the address bar.
    if (-not $source) {
        $edits = $root.FindAll($desc,(Where-Property $AE::ControlTypeProperty $CT::Edit))
        foreach ($field in $edits) {
            if ($field.Current.IsOffscreen -or $field.Current.BoundingRectangle.Bottom -gt $doc.Current.BoundingRectangle.Top) {continue}
            try {
                $v=$field.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
                if ($v -match '^(https://)?game\.granbluefantasy\.jp(/|$)') { $source=$v; break }
            } catch {}
        }
    }
    if ($source -notmatch '^(https://)?game\.granbluefantasy\.jp(/|$)') {exit 13}
    $text = $doc.GetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern).DocumentRange.GetText(-1)
    if ([string]::IsNullOrWhiteSpace($text)) {exit 14}
    if ($SieteRows) {
        # Use the same verified document for the text and each row position.
        # A second PowerShell invocation can cross the next countdown tick.
        $rows = @()
        $nodes = $doc.FindAll($desc, [System.Windows.Automation.Condition]::TrueCondition)
        foreach ($node in $nodes) {
            $label = $node.Current.Name
            if ($label -notmatch '^\d{2}:\d{2}:\d{2}$') {continue}
            $rect = $node.Current.BoundingRectangle
            if (-not $rect.IsEmpty) {
                $rows += ("{0}`t{1}" -f [int][math]::Round($rect.Top), $label)
            }
        }
        $text = @{text=$text; layout=($rows -join "`n")} | ConvertTo-Json -Compress
    }
    [Console]::Write($text)
} catch { exit 20 }
