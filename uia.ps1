param(
    [Parameter(Mandatory=$true)][ValidateSet('text','bookmark','clickname')][string]$Action,
    [Parameter(Mandatory=$true)][long]$Hwnd,
    [string]$ButtonName = ''
)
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
    if ($Action -eq 'text') {
        [Console]::Write($text)
        exit 0
    }
    if ($text -match 'captcha|verification|authentication|security check|認証|画像の文字|不正な|验证码|驗證碼') {exit 15}
    $parent=$doc
    if ($Action -eq 'bookmark') {
        $parent=$root
        $ButtonName='本'
    } elseif ($ButtonName -ne '救援依頼一覧へ') {exit 16}
    $all=$parent.FindAll($desc,(Where-Property $AE::NameProperty $ButtonName))
    $buttons=@($all | Where-Object {$_.Current.ControlType -eq $CT::Button -and $_.Current.IsEnabled -and -not $_.Current.IsOffscreen})
    if ($buttons.Count -ne 1) {exit 17}
    $button=$buttons[0]
    if ($Action -eq 'bookmark' -and $button.Current.BoundingRectangle.Bottom -gt $doc.Current.BoundingRectangle.Top) {exit 18}
    if (-not $root.Current.HasKeyboardFocus) {
        $active=$AE::FocusedElement
        if ($null -eq $active) {exit 19}
        $walker=[System.Windows.Automation.TreeWalker]::RawViewWalker
        for ($i=0; $i -lt 80 -and $null -ne $active -and $active.Current.NativeWindowHandle -ne $Hwnd; $i++) {
            $active=$walker.GetParent($active)
        }
        if ($null -eq $active -or $active.Current.NativeWindowHandle -ne $Hwnd) {exit 19}
    }
    $button.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
    [Console]::Write('OK')
} catch { exit 20 }
