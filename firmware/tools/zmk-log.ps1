<#
.SYNOPSIS
  Читает лог ZMK по USB (прошивка debug-usblog) из COM-порта.

.EXAMPLE
  .\zmk-log.ps1                          # весь лог, пока не нажмёте Ctrl+C
  .\zmk-log.ps1 -Filter 'ADC|State of|BAS|battery'
  .\zmk-log.ps1 -Seconds 30 -OutFile log.txt
#>
param(
    [string]$Port = "",          # например COM5; пусто = найти по USB VID/PID ZMK (1D50:615E)
    [string]$Filter = "",
    [int]$Seconds = 0,
    [string]$OutFile = ""
)

if (-not $Port) {
    $dev = Get-PnpDevice -PresentOnly -Class Ports -ErrorAction SilentlyContinue |
        Where-Object { $_.InstanceId -match 'VID_1D50&PID_615E' } | Select-Object -First 1
    if (-not $dev) {
        Write-Host "COM-порт ZMK не найден. Прошита debug-usblog и половина подключена по USB (кабель с данными)?" -ForegroundColor Red
        Get-PnpDevice -PresentOnly -Class Ports -ErrorAction SilentlyContinue | Format-Table FriendlyName, InstanceId -AutoSize
        exit 1
    }
    if ($dev.FriendlyName -match '\((COM\d+)\)') { $Port = $Matches[1] }
}
Write-Host "Читаю $Port (Ctrl+C для выхода)" -ForegroundColor Cyan

$sp = New-Object System.IO.Ports.SerialPort $Port, 115200
$sp.DtrEnable = $true      # без DTR Zephyr CDC ACM ничего не отправляет
$sp.RtsEnable = $true
$sp.ReadTimeout = 500
$sp.Open()
$start = Get-Date
try {
    while ($Seconds -le 0 -or ((Get-Date) - $start).TotalSeconds -lt $Seconds) {
        try { $line = $sp.ReadLine() } catch [System.TimeoutException] { continue }
        $line = $line.TrimEnd("`r")
        if ($Filter -and $line -notmatch $Filter) { continue }
        Write-Host $line
        if ($OutFile) { Add-Content -Path $OutFile -Value $line -Encoding UTF8 }
    }
}
finally { $sp.Close() }
