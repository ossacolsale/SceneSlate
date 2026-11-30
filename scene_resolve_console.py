"""Read-only Windows UI Automation capability inventory; no Resolve API or keys."""
import subprocess
import sys

SCRIPT=r'''
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$processes=@(Get-Process -Name Resolve -ErrorAction SilentlyContinue)
if($processes.Count -ne 1){throw "Expected exactly one Resolve process"}
$p=$processes[0]
"RESOLVE_PID $($p.Id)"
$root=[System.Windows.Automation.AutomationElement]::RootElement
$condition=New-Object System.Windows.Automation.PropertyCondition -ArgumentList ([System.Windows.Automation.AutomationElement]::ProcessIdProperty),([int]$p.Id)
$windows=$root.FindAll([System.Windows.Automation.TreeScope]::Children,$condition)
foreach($w in $windows){
  "WINDOW $($w.Current.Name) HWND=$($w.Current.NativeWindowHandle)"
  $all=$w.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition)
  foreach($e in $all){
    try{
      $patterns=@($e.GetSupportedPatterns() | ForEach-Object {$_.ProgrammaticName})
      if($patterns -match 'TextPattern|ValuePattern|InvokePattern'){
        "CONTROL type=$($e.Current.ControlType.ProgrammaticName) name=$($e.Current.Name) id=$($e.Current.AutomationId) class=$($e.Current.ClassName) patterns=$($patterns -join ',')"
      }
    }catch{"CONTROL_UNAVAILABLE"}
  }
}
"SS_UIA_INVENTORY_END"
'''
def probe_console():
    if sys.platform!='win32':
        raise RuntimeError('Windows only')
    result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',SCRIPT],
        capture_output=True,encoding='utf-8',errors='replace',timeout=30,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode or 'SS_UIA_INVENTORY_END' not in result.stdout:
        raise RuntimeError(result.stderr or 'Incomplete UI Automation inventory')
    return result.stdout

if __name__=='__main__':
    print(probe_console())
