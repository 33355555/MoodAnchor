param(
    [string]$Port = 'COM6',
    [ValidateRange(5, 3600)][int]$Seconds = 30,
    [string]$Output,
    [string]$IarBin = 'F:\IAR\common\bin',
    [switch]$CaptureOnly
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'
$firmware = Join-Path $project 'firmware'
$iar = Join-Path $firmware 'maplepilot\iar'
$settings = Join-Path $iar 'project_config\settings'
$general = Join-Path $settings 'maplepilot.Debug.general.xcl'
$driver = Join-Path $settings 'maplepilot.Debug.driver.xcl'
$image = Join-Path $iar 'Debug_m4\Exe\maplepilot.out'
$collector = Join-Path $PSScriptRoot 'capture_ppg_uart.py'

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Run 01_setup.bat first.'
}

if (-not $CaptureOnly) {
    $builder = Join-Path $IarBin 'iarbuild.exe'
    $debugger = Join-Path $IarBin 'cspybat.exe'
    foreach ($path in @($builder, $debugger, $general, $driver)) {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "Missing build or debugger input: $path"
        }
    }
    & $builder (Join-Path $iar 'project_config\maplepilot.ewp') -make Debug -log warnings -parallel 4
    if ($LASTEXITCODE -ne 0) { throw "IAR build failed ($LASTEXITCODE)." }

    # The application runs continuously, so C-SPY ends the session on its timer.
    & $debugger -f $general --debug_file $image --timeout 25000 --leave_target_running --backend -f $driver
    if ($LASTEXITCODE -ne 0) { throw "C-SPY failed ($LASTEXITCODE)." }
}

$captureArgs = @($Port, '--seconds', $Seconds)
if ($Output) { $captureArgs += @('--output', $Output) }
if (-not $CaptureOnly) { $captureArgs += '--after-flash' }
& $python $collector @captureArgs
exit $LASTEXITCODE

