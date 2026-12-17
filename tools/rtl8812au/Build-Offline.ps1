# Builds the same production radio without vcpkg, using pinned local libusb
# sources. Run in an x64 MSVC build environment. No device or elevation needed.
param(
  [Parameter(Mandatory = $true)][string]$LibusbSource,
  [string]$WinawdlSource,
  [string]$BuildDir,
  [string]$CMake = 'cmake',
  [string]$Python = 'python'
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
if (-not $WinawdlSource) { $WinawdlSource = Join-Path $repo 'third_party/winawdl' }
if (-not $BuildDir) { $BuildDir = Join-Path $repo 'build/rtlradio' }
$WinawdlSource = (Resolve-Path -LiteralPath $WinawdlSource).Path
$LibusbSource = (Resolve-Path -LiteralPath $LibusbSource).Path
foreach ($patch in 'rtl', 'usb', 'c822', '8812au') {
  & $Python -I (Join-Path $repo "scripts/patch-radio-$patch.py") $WinawdlSource
  if ($LASTEXITCODE) { throw "$patch patch failed" }
}
$savedVcpkg = $env:VCPKG_ROOT
try {
  $env:VCPKG_ROOT = ''
  $module = (Join-Path $PSScriptRoot 'cmake').Replace('\', '/')
  & $CMake -S "$WinawdlSource/radio" -B $BuildDir -G Ninja `
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded `
    "-DCMAKE_MODULE_PATH=$module" "-DLIBUSB_SOURCE=$($LibusbSource.Replace('\', '/'))" `
    "-DPython3_EXECUTABLE=$Python"
  if ($LASTEXITCODE) { throw 'CMake configure failed' }
  $tests = @('rtl8812au_usb_test', 'pipe_server_test', 'block_ack_test', 'reorder_buffer_test',
             'outgoing_session_test', 'dma_address_test', 'rate_ladder_test',
             'frame_capture_test', 'channel_width_test')
  & $CMake --build $BuildDir --parallel 12 --target winawdl_radio @tests
  if ($LASTEXITCODE) { throw 'Native build failed' }
  foreach ($test in $tests) {
    & (Join-Path $BuildDir "$test.exe")
    if ($LASTEXITCODE) { throw "$test failed" }
  }
} finally { $env:VCPKG_ROOT = $savedVcpkg }
