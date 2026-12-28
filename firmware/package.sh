#!/usr/bin/env bash
# Раскладывает собранные .uf2 для артефакта и релиза и пишет notes.md.
#   $1 - каталог со скачанными артефактами (плоский)
#   $2 - каталог артефакта (dist/), рядом создаётся release/ и notes.md
set -euo pipefail

raw="$1"
dist="$2"
rel="release"
main_variant="uicpal"
keyboards="ergonaut_one ergonaut_one_s"

rm -rf "$dist" "$rel"
mkdir -p "$dist" "$rel"

short_sha="${GITHUB_SHA:-local}"
short_sha="${short_sha:0:7}"

zmk_sha="?"; ergonaut_sha="?"
if [ -f "$raw/build-info.txt" ]; then
  zmk_sha="$(sed -n 's/^zmk=//p' "$raw/build-info.txt")"
  ergonaut_sha="$(sed -n 's/^ergonaut=//p' "$raw/build-info.txt")"
fi

# основные прошивки - прямо в корень
missing=""
for f in settings_reset-$main_variant.uf2 \
         $(for k in $keyboards; do for s in left right; do echo "$k-$s-$main_variant.uf2"; done; done); do
  if [ -f "$raw/$f" ]; then
    cp "$raw/$f" "$dist/" && cp "$raw/$f" "$rel/"
  else
    missing="$missing $f"
  fi
done

# тестовые - по папкам / zip на вариант
test_variants=""
for f in "$raw"/*.uf2; do
  case "$(basename "$f")" in *-"$main_variant".uf2) continue ;; esac
  # имя варианта может содержать '-': берём всё после "<kb>-<side>-"
  b="$(basename "$f" .uf2)"
  v="$(echo "$b" | sed -E 's/^(ergonaut_one_s|ergonaut_one)-(left|right)-//')"
  mkdir -p "$dist/tests/$v"
  cp "$f" "$dist/tests/$v/"
  case " $test_variants " in *" $v "*) ;; *) test_variants="$test_variants $v" ;; esac
done
for v in $test_variants; do
  (cd "$dist/tests/$v" && zip -q -j "../../../$rel/tests-$v.zip" ./*.uf2)
done

describe() {
  case "$1" in
    test-dcdc)     echo "DC/DC как в оригинальной XIAO (только правка flash). **Ожидается нагрев** - проверка, что виноват именно DC/DC. Сразу отключайте, если греется." ;;
    test-rcclk)    echo "Основная + 32 кГц от внутреннего RC вместо кварца. Для проверки обрывов Bluetooth." ;;
    test-expconn)  echo "Основная + CONFIG_ZMK_BLE_EXPERIMENTAL_CONN (отключает 2M PHY, связь на 1M). **Шить в обе половины.** Для проверки залипаний и обрывов." ;;
    test-reg0ldo)  echo "Основная + выключен DC/DC REG0 (вход VDDH). **Шить в обе половины.** Проверка, что проблемы от батареи из-за питания." ;;
    test-batcal)   echo "Основная + индикатор заряда с поправленным коэффициентом делителя (0.171 вместо 0.338). **Шить в обе половины.** Проверка: процент должен падать по мере разряда. Заряд обеих половин виден в zmk-battery-center." ;;
    test-rgbled)   echo "Как test-batcal, плюс RGB-светодиод контроллера: при включении мигает цветом заряда (зелёный >80%, жёлтый, красный <20%), затем статусом Bluetooth (синий - подключено, жёлтый - ищет, красный - нет связи). **Шить в обе половины.**" ;;
    debug-batcal)  echo "Как test-rgbled, плюс логи по USB и замер батареи каждые 10 с. Для калибровки." ;;
    debug-usblog)  echo "Основная + логи по USB (COM-порт, 115200), батарея измеряется каждые 10 с. Для отладки, батарею расходует быстрее." ;;
    *)             echo "" ;;
  esac
}

{
  echo "Коммит: \`$short_sha\` · ZMK: \`$zmk_sha\` · ergonautkb-zmk-module: \`$ergonaut_sha\` · плата: \`xiao_ble//zmk\` + правки для **UICPAL MINI nRF52840**"
  echo
  echo "## Что прошивать"
  echo
  echo "| Клавиатура | Левая половина (главная, к ней подключается ПК) | Правая половина |"
  echo "|---|---|---|"
  echo "| Ergonaut One | \`ergonaut_one-left-$main_variant.uf2\` | \`ergonaut_one-right-$main_variant.uf2\` |"
  echo "| Ergonaut One S | \`ergonaut_one_s-left-$main_variant.uf2\` | \`ergonaut_one_s-right-$main_variant.uf2\` |"
  echo
  echo "На **One S** при включении активна QWERTY. Удерживайте пробел (Nav) и дважды нажмите третью слева клавишу верхнего ряда для Colemak DH или четвёртую для QWERTY. Язык ОС переключается отдельно."
  echo
  echo "Удерживайте Tab на One S для управления мышью. Справа домашний ряд перемещает указатель, нижний ряд прокручивает страницу. Backspace — левая кнопка, Enter — правая, Delete — средняя."
  echo
  echo "\`settings_reset-$main_variant.uf2\` - сброс сопряжений. Если половинки не видят друг друга или вы переключаетесь между One и One S: прошить его в **обе** половины, потом основную прошивку, потом заново подключить клавиатуру к ПК."
  echo
  echo "Как прошить: подключить половину по USB, дважды быстро нажать reset - появится диск, скопировать на него .uf2."
  echo
  echo "Основная прошивка (\`$main_variant\`): REG1 в режиме LDO (на клоне нет катушки для DC/DC) + JEDEC ID flash Winbond \`ef 40 15\`. Индикатор заряда отключён: на UICPAL он измеряется неверно."
  if [ -n "$test_variants" ]; then
    echo
    echo "## Тестовые сборки"
    echo
    echo "| Архив | Что это |"
    echo "|---|---|"
    for v in $test_variants; do echo "| \`tests-$v.zip\` | $(describe "$v") |"; done
  fi
  if [ -n "$missing" ]; then
    echo
    echo "> **Не собрались:**$missing"
  fi
} > notes.md

cat notes.md
[ -n "${GITHUB_STEP_SUMMARY:-}" ] && cat notes.md >> "$GITHUB_STEP_SUMMARY"

if [ -n "${GITHUB_OUTPUT:-}" ]; then
  echo "short_sha=$short_sha" >> "$GITHUB_OUTPUT"
  if [ -z "$missing" ]; then echo "main_complete=true" >> "$GITHUB_OUTPUT"; else echo "main_complete=false" >> "$GITHUB_OUTPUT"; fi
fi
