<#
.SYNOPSIS
  Показывает RSSI (уровень сигнала, дБм) BLE-устройства, как его видит Bluetooth-адаптер этого ПК.

.DESCRIPTION
  Слушает BLE-рекламу (advertising). Клавиатура рекламирует себя, только когда текущий
  BT-профиль ZMK НЕ подключён: переключите клавиатуру на свободный профиль
  (в Miryoku: слой Media, BT_SEL 1..4), и она начнёт рекламировать себя.

  Чем ближе к 0, тем лучше:  > -60 отлично, -60..-75 нормально, -75..-85 на грани, < -85 будут обрывы.

.EXAMPLE
  .\ble-rssi.ps1                    # ищет "Ergonaut"
  .\ble-rssi.ps1 -Name "MX Master"  # сравнить с другим устройством
  .\ble-rssi.ps1 -List              # показать все устройства, которые видит адаптер
#>
param(
    [string]$Name = "Ergonaut",
    [int]$Seconds = 0,          # 0 = пока не нажмёте Ctrl+C
    [switch]$List
)

# Windows PowerShell 5.1 не умеет подписываться на события WinRT, поэтому их ловит
# небольшой класс на C#. Он один раз компилируется системным csc.exe из .NET Framework в %TEMP%.
$fw = [Runtime.InteropServices.RuntimeEnvironment]::GetRuntimeDirectory()
$wm = "$env:windir\System32\WinMetadata"
$dll = Join-Path $env:TEMP 'BleRssiScanner-v1.dll'
if (-not (Test-Path $dll)) {
    $src = Join-Path $env:TEMP 'BleRssiScanner-v1.cs'
    Set-Content -Path $src -Encoding UTF8 -Value @'
using System;
using System.Collections.Concurrent;
using System.Runtime.InteropServices.WindowsRuntime;
using Windows.Foundation;
using Windows.Devices.Bluetooth.Advertisement;
using H = Windows.Foundation.TypedEventHandler<Windows.Devices.Bluetooth.Advertisement.BluetoothLEAdvertisementWatcher, Windows.Devices.Bluetooth.Advertisement.BluetoothLEAdvertisementReceivedEventArgs>;
public class BleRssiScanner {
    public ConcurrentQueue<string> Queue = new ConcurrentQueue<string>();
    BluetoothLEAdvertisementWatcher w;
    public string Start() {
        w = new BluetoothLEAdvertisementWatcher();
        w.ScanningMode = BluetoothLEScanningMode.Active;
        H h = (s, a) => Queue.Enqueue(a.BluetoothAddress.ToString("X12") + "\t" + a.RawSignalStrengthInDBm + "\t" + a.Advertisement.LocalName);
        // старый csc (C# 5) не умеет события WinRT напрямую - подписываемся через reflection
        var ev = typeof(BluetoothLEAdvertisementWatcher).GetEvent("Received");
        var add = (Func<H, EventRegistrationToken>)Delegate.CreateDelegate(typeof(Func<H, EventRegistrationToken>), w, ev.GetAddMethod());
        var rem = (Action<EventRegistrationToken>)Delegate.CreateDelegate(typeof(Action<EventRegistrationToken>), w, ev.GetRemoveMethod());
        WindowsRuntimeMarshal.AddEventHandler(add, rem, h);
        w.Start();
        System.Threading.Thread.Sleep(300);
        return w.Status.ToString();
    }
    public void Stop() { if (w != null) w.Stop(); }
}
'@
    & "$fw\csc.exe" /nologo /target:library "/out:$dll" `
        "/r:$fw\System.Runtime.WindowsRuntime.dll" "/r:$fw\System.Runtime.dll" `
        "/r:$fw\System.Runtime.InteropServices.WindowsRuntime.dll" `
        "/r:$wm\Windows.Devices.winmd" "/r:$wm\Windows.Foundation.winmd" $src
    if (-not (Test-Path $dll)) { Write-Host "Не удалось скомпилировать сканер" -ForegroundColor Red; exit 1 }
}
[Reflection.Assembly]::LoadFrom($dll) | Out-Null

$names = @{}      # адрес -> имя (имя приходит не в каждом пакете)
$samples = New-Object System.Collections.Generic.List[int]
$seen = @{}       # для -List: адрес -> последний RSSI

$scanner = New-Object BleRssiScanner
$status = $scanner.Start()
if ($status -ne 'Started') {
    Write-Host "Не удалось запустить сканирование (статус: $status). Bluetooth включён?" -ForegroundColor Red
    exit 1
}

if ($List) { Write-Host "Сканирую... (Ctrl+C для выхода)" }
else { Write-Host "Ищу устройство с именем, содержащим '$Name'... (Ctrl+C для выхода)" }

$start = Get-Date
$lastListPrint = Get-Date
try {
    while ($Seconds -le 0 -or ((Get-Date) - $start).TotalSeconds -lt $Seconds) {
        $item = $null
        if (-not $scanner.Queue.TryDequeue([ref]$item)) { Start-Sleep -Milliseconds 50; continue }
        $addr, $rssi, $n = $item -split "`t", 3
        $rssi = [int]$rssi
        if ($n) { $names[$addr] = $n }
        $n = $names[$addr]

        if ($List) {
            $seen[$addr] = "{0,5} дБм  {1}" -f $rssi, $n
            if (((Get-Date) - $lastListPrint).TotalSeconds -ge 3) {
                Clear-Host
                Write-Host ("Видно устройств: {0}  ({1:HH:mm:ss})" -f $seen.Count, (Get-Date))
                $seen.GetEnumerator() | Sort-Object Name | ForEach-Object { "{0}  {1}" -f $_.Key, $_.Value }
                $lastListPrint = Get-Date
            }
            continue
        }

        if (-not $n -or $n -notlike "*$Name*") { continue }
        $samples.Add($rssi)
        $recent = $samples | Select-Object -Last 10
        $avg = [math]::Round(($recent | Measure-Object -Average).Average, 1)
        $color = if ($rssi -gt -60) { 'Green' } elseif ($rssi -gt -75) { 'Yellow' } elseif ($rssi -gt -85) { 'DarkYellow' } else { 'Red' }
        $bar = '#' * [math]::Max(0, [math]::Min(50, 100 + $rssi))
        Write-Host ("{0:HH:mm:ss}  {1,4} дБм  ср.10: {2,6}  {3}" -f (Get-Date), $rssi, $avg, $bar) -ForegroundColor $color
    }
}
finally {
    $scanner.Stop()
    if (-not $List -and $samples.Count -gt 0) {
        $m = $samples | Measure-Object -Average -Minimum -Maximum
        Write-Host ("`nПакетов: {0}   среднее: {1:N1}   мин: {2}   макс: {3} дБм" -f $m.Count, $m.Average, $m.Minimum, $m.Maximum)
    }
}
