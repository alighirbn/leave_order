# طباعة ملف Word على الطابعة الافتراضية عبر Word نفسه (بدون فتح نافذة).
#   -TwoUp : «صفحتان لكل ورقة» (2 pages per sheet) — لأوامر مدير القسم ذات النسختين.
#   -ToFile: يطبع إلى ملف (.prn) بدل الورق — للفحص فقط.
#   -DryRun: يفتح الملف ويطبع المعلومات فقط (بدون طباعة).
param([Parameter(Mandatory = $true)][string]$Path, [switch]$TwoUp, [string]$ToFile = "", [switch]$DryRun)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$w = $null
try {
    $w = New-Object -ComObject Word.Application
    $w.Visible = $false
    $w.DisplayAlerts = 0
    $d = $w.Documents.Open($Path, $false, $true)          # ConfirmConversions=false, ReadOnly=true
    $pages = $d.ComputeStatistics(2)
    $printer = $w.ActivePrinter
    if (-not $DryRun) {
        # وسائط مسمّاة فقط (تمرير [Type]::Missing للوسائط المتروكة يسبب خطأ «The number must be between -32765 and 32767»)
        $names = @("Background")
        $vals = @($false)
        if ($TwoUp) { $names += "PrintZoomColumn", "PrintZoomRow"; $vals += [int16]2, [int16]1 }
        if ($ToFile) { $names += "PrintToFile", "OutputFileName"; $vals += $true, $ToFile }
        [void]$d.GetType().InvokeMember("PrintOut", [Reflection.BindingFlags]::InvokeMethod, $null, $d,
            [object[]]$vals, $null, $null, [string[]]$names)
    }
    $no = 0
    $d.Close([ref]$no)
    Write-Output ("OK|" + $pages + "|" + $printer)
} catch {
    $e = $_.Exception
    while ($e.InnerException) { $e = $e.InnerException }
    Write-Output ("ERR|" + $e.Message)
    exit 1
} finally {
    if ($w) {
        # Quit في Word يأخذ وسائط بالمرجع ([ref])؛ وإذا فشل نتأكد ما يبقى Word مخفي معلّق بالخلفية
        try { $no = 0; $w.Quit([ref]$no) } catch { }
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($w)
        $w = $null
        [GC]::Collect(); [GC]::WaitForPendingFinalizers()
    }
}
