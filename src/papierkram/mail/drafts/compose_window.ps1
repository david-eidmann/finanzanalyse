<#
  Thunderbird's compose window through UI Automation, for 'papierkram mail entwurf' (docs/mail.md, "Entwuerfe").
  ASCII only on purpose: Windows PowerShell 5.1 reads a script without BOM in the ANSI code page.
  Never takes the focus and never types: it finds the top-level windows of the thunderbird processes whose
  title is '<prefix><subject>' or '<prefix><subject> - <brand>' (Unicode isolation marks removed), and
    count  reports how many there are;
    save   presses the save button of the one window: the element with AutomationId 'button-save' only offers
           ExpandCollapse, its descendant of ControlType Group takes InvokePattern.Invoke();
    close  closes the one window with WindowPattern.Close() and reports how many are left after CloseWaitMs.
  Texts come base64-encoded (UTF-8) as arguments; nothing is spliced into this code.
  Output: one line of JSON (done, windows, reason); exit code 0 unless the call itself is wrong.
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet('count', 'save', 'close')][string]$Action,
    [Parameter(Mandatory = $true)][string]$SubjectBase64,
    [Parameter(Mandatory = $true)][string]$PrefixBase64,
    [string]$ProcessName = 'thunderbird',
    [int]$CloseWaitMs = 2000
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false

function Write-Result([bool]$Done, [int]$Windows, [string]$Reason) {
    $result = [ordered]@{ done = $Done; windows = $Windows; reason = $Reason }
    [Console]::Out.WriteLine((ConvertTo-Json -Compress -InputObject $result))
}

function ConvertFrom-Base64Text([string]$Text) {
    return [System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String($Text))
}

function Get-PlainTitle([string]$Name) {
    if ($null -eq $Name) { return '' }
    return $Name.Replace([string][char]0x2068, '').Replace([string][char]0x2069, '')
}

function Find-ComposeWindows([string]$Wanted) {
    $found = New-Object System.Collections.ArrayList
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    foreach ($process in @(Get-Process -Name $ProcessName -ErrorAction SilentlyContinue)) {
        $byProcess = New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::ProcessIdProperty, $process.Id)
        foreach ($window in $root.FindAll([System.Windows.Automation.TreeScope]::Children, $byProcess)) {
            $title = Get-PlainTitle $window.Current.Name
            if ($title -ceq $Wanted -or $title.StartsWith($Wanted + ' - ', [System.StringComparison]::Ordinal)) {
                [void]$found.Add($window)
            }
        }
    }
    return ,$found
}

try {
    Add-Type -AssemblyName UIAutomationClient
    Add-Type -AssemblyName UIAutomationTypes
    $wanted = (ConvertFrom-Base64Text $PrefixBase64) + (ConvertFrom-Base64Text $SubjectBase64)
    $windows = Find-ComposeWindows $wanted

    if ($Action -eq 'count') {
        Write-Result $true $windows.Count ''
        exit 0
    }
    if ($windows.Count -ne 1) {
        Write-Result $false $windows.Count 'window-count'
        exit 0
    }
    $window = $windows[0]

    if ($Action -eq 'save') {
        $byId = New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::AutomationIdProperty, 'button-save')
        $button = $window.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $byId)
        if ($null -eq $button) {
            Write-Result $false 1 'no-save-button'
            exit 0
        }
        $byType = New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
            [System.Windows.Automation.ControlType]::Group)
        $group = $button.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $byType)
        if ($null -eq $group) {
            Write-Result $false 1 'no-save-group'
            exit 0
        }
        $invoke = $null
        if (-not $group.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$invoke)) {
            Write-Result $false 1 'no-invoke-pattern'
            exit 0
        }
        $invoke.Invoke()
        Write-Result $true 1 ''
        exit 0
    }

    # close
    $pattern = $null
    if (-not $window.TryGetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern, [ref]$pattern)) {
        Write-Result $false 1 'no-window-pattern'
        exit 0
    }
    $pattern.Close()
    Start-Sleep -Milliseconds $CloseWaitMs
    $left = (Find-ComposeWindows $wanted).Count
    Write-Result ($left -eq 0) $left $(if ($left -eq 0) { '' } else { 'still-open' })
    exit 0
}
catch {
    Write-Result $false -1 ('error: ' + $_.Exception.GetType().Name + ': ' + $_.Exception.Message)
    exit 0
}
