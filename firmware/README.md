# Прошивки Ergonaut One / One S для UICPAL MINI nRF52840

Собирает workflow [`.github/workflows/ergonaut.yml`](../.github/workflows/ergonaut.yml).

## Где брать прошивки

- **Последняя сборка master**: релиз [`latest`](../../releases/tag/latest), обновляется при каждом push в `master`.
- **Стабильные версии**: релизы с тегами `v*`. Чтобы выпустить версию:
  ```
  git tag v1.0
  git push origin v1.0
  ```
- **Сборки из других веток / PR**: артефакт `firmware-<sha>` на странице запуска в Actions.

В описании релиза есть таблица, какой файл на какую половину.
Имена файлов: `<клавиатура>-<половина>-<вариант>.uf2`, например `ergonaut_one_s-left-uicpal.uf2`.
Левая половина — главная, к ней подключается ПК.

## Раскладки Ergonaut One S

При включении активна **Base — QWERTY**. С русской раскладкой Windows это ЙЦУКЕН. Для английского выберите English (US). Смена слоя на клавиатуре и смена языка в системе независимы.

Удерживайте пробел (Nav). В верхнем ряду левой половины, считая от внешнего края, дважды нажмите нужную клавишу и отпустите пробел.

| Позиция | Результат |
|---|---|
| Третья | Extra — Colemak DH |
| Четвёртая | Base — QWERTY |

В русском режиме буквы х, ъ, ж, ё находятся на Num (удерживайте Backspace), их заглавные варианты — на Sym (удерживайте Enter). Выбор алфавитов задан в [конфигурации One S](../config/ergonaut_one_s.keymap). У 42-клавишной Ergonaut One отдельная конфигурация.

### Управление мышью на One S

Удерживайте Tab левым большим пальцем. Справа указательный, средний, безымянный и мизинец управляют указателем в домашнем ряду и прокруткой в нижнем. Порядок в обоих рядах один и тот же — влево, вниз, вверх, вправо.

| Действие | QWERTY | Colemak DH |
|---|---|---|
| Указатель | J K L ' | N E I O |
| Прокрутка | M , . / | H , . / |

Под правым большим пальцем от центра к краю расположены правая, левая и средняя кнопки мыши (Enter, Backspace, Delete). Чтобы перетаскивать объект, удерживайте Tab и Backspace, перемещайте указатель и отпустите Backspace. Названия клавиш в таблице относятся к английской раскладке. Позиции не зависят от языка ОС.

Если после обновления через USB мышь работает, а через Bluetooth только печатаются буквы, удалите старое сопряжение в операционной системе и подключите клавиатуру заново на свободном профиле Bluetooth. Обновлённая прошивка добавляет в описание HID отчёт мыши.

## Варианты

| Вариант | Что внутри |
|---|---|
| `uicpal` | основная: `ldo` + `flash-winbond` + `no-battery` (индикатор заряда отключён) |
| `test-dcdc` | `dcdc` + `flash-winbond` — поведение стоковой XIAO, **греется** |
| `test-rcclk` | основная + `lfclk-rc.conf` |
| `test-expconn` | основная + `exp-conn.conf` (1M PHY), шить в обе половины |
| `test-reg0ldo` | основная + `reg0-ldo` (REG0 без DC/DC), шить в обе половины |
| `test-batcal` | основная + индикатор заряда: `vbat-hog` (P0.14 всегда 0) + `battery-cal` (делитель 0.171) + `battery-center` (заряд обеих половин для zmk-battery-center) |
| `test-rgbled` | `test-batcal` + шилд `rgbled_adapter` из [zmk-rgbled-widget](https://github.com/caksoylar/zmk-rgbled-widget): индикация заряда и связи RGB-светодиодом, `rgbled-uicpal` переставляет каналы под разводку клона |
| `debug-batcal` | `test-rgbled` + логи по USB и замер каждые 10 с |
| `debug-usblog` | основная + snippet `zmk-usb-logging` |

Фрагменты лежат в [`fragments/`](fragments). Чтобы добавить вариант, создайте фрагмент
(`.overlay` для devicetree или `.conf` для Kconfig) и добавьте строку в `matrix.variant`
в workflow. Описание для релиза добавляется в `describe()` в [`package.sh`](package.sh).

Раскладка Miryoku настраивается как обычно, в [`miryoku/custom_config.h`](../miryoku/custom_config.h).

> Правки для UICPAL больше не лежат в `config/xiao_ble.overlay`: их добавляет только этот workflow.
> Прошивки из старых workflow miryoku (`Build Inputs` и др.) на UICPAL будут **греться**.

## Замер уровня сигнала (RSSI)

[`tools/ble-rssi.ps1`](tools/ble-rssi.ps1) показывает RSSI клавиатуры так, как его видит Bluetooth-адаптер ПК.
Клавиатура должна рекламировать себя: переключите её на свободный BT-профиль (слой Media), потом верните обратно.

```
powershell -ExecutionPolicy Bypass -File firmware\tools\ble-rssi.ps1            # ищет "Ergonaut"
powershell -ExecutionPolicy Bypass -File firmware\tools\ble-rssi.ps1 -List      # все видимые устройства
```
