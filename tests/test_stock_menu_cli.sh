#!/bin/sh
set -eu
bin=${1:-./build/d3300_stock_menu}

check() {
    keys=$1
    name=$2
    expected=$3
    output=$(printf '%s\n' "$keys" | "$bin")
    actual=$(printf '%s\n' "$output" | sed '1,2d')
    if [ "$actual" != "$expected" ]; then
        printf 'FAIL %s\nEXPECTED:\n%s\nACTUAL:\n%s\n' "$name" "$expected" "$actual" >&2
        exit 1
    fi
    printf 'PASS %s\n' "$name"
}

check 'masdxq' 'tabs, list, half-press' 'Shooting | brightness 0
Items | Shooting > Image quality
Tabs | Shooting
Tabs | Setup
Items | Setup > Monitor brightness
Shooting | brightness 0'

check 'masddwemxq' 'OK commits; exit preserves it' 'Shooting | brightness 0
Items | Shooting > Image quality
Tabs | Shooting
Tabs | Setup
Items | Setup > Monitor brightness
Options | Monitor brightness: 0 (saved: 0)
Options | Monitor brightness: 1 (saved: 0)
Items | Setup > Monitor brightness
Shooting | brightness 1'

check 'masddwmmedaxq' 'MENU and left discard; right is not OK' 'Shooting | brightness 0
Items | Shooting > Image quality
Tabs | Shooting
Tabs | Setup
Items | Setup > Monitor brightness
Options | Monitor brightness: 0 (saved: 0)
Options | Monitor brightness: 1 (saved: 0)
Shooting | brightness 0
Items | Setup > Monitor brightness
Options | Monitor brightness: 0 (saved: 0)
Items | Setup > Monitor brightness
Shooting | brightness 0'

check 'masddwxq' 'half-press discards pending edit' 'Shooting | brightness 0
Items | Shooting > Image quality
Tabs | Shooting
Tabs | Setup
Items | Setup > Monitor brightness
Options | Monitor brightness: 0 (saved: 0)
Options | Monitor brightness: 1 (saved: 0)
Shooting | brightness 0'

check 'masssdwq' 'empty Recent cannot enter item list' 'Shooting | brightness 0
Items | Shooting > Image quality
Tabs | Shooting
Tabs | Setup
Tabs | Retouch
Tabs | Recent settings
Tabs | Retouch'

check 'q' 'quit without touching menu' 'Shooting | brightness 0'

check 'masddwwwwwweq' 'brightness clamps at +5' 'Shooting | brightness 0
Items | Shooting > Image quality
Tabs | Shooting
Tabs | Setup
Items | Setup > Monitor brightness
Options | Monitor brightness: 0 (saved: 0)
Options | Monitor brightness: 1 (saved: 0)
Options | Monitor brightness: 2 (saved: 0)
Options | Monitor brightness: 3 (saved: 0)
Options | Monitor brightness: 4 (saved: 0)
Options | Monitor brightness: 5 (saved: 0)
Options | Monitor brightness: 5 (saved: 0)
Items | Setup > Monitor brightness'

check 'iererrxq' 'top INFO toggles; rear i and OK do not toggle it' 'Shooting | brightness 0
INFO | ISO 100, EV 0.0
Shooting | brightness 0
INFO | ISO 100, EV 0.0
Shooting | brightness 0'

check 'ridswesseiirq' 'rear i opens quick settings; OK commits ISO' 'Shooting | brightness 0
INFO | ISO 100, EV 0.0
Quick settings | > ISO sensitivity: 100
Quick settings | > Exposure compensation: 0.0
Quick settings | > ISO sensitivity: 100
ISO options | 100 (saved: 100)
ISO options | 200 (saved: 100)
ISO options | 400 (saved: 100)
Quick settings | > ISO sensitivity: 400
INFO | ISO 400, EV 0.0
Quick settings | > ISO sensitivity: 400'

check 'riesxriesaewq' 'half-press and left discard; ISO clamps at 100' 'Shooting | brightness 0
INFO | ISO 100, EV 0.0
Quick settings | > ISO sensitivity: 100
ISO options | 100 (saved: 100)
ISO options | 200 (saved: 100)
Shooting | brightness 0
INFO | ISO 100, EV 0.0
Quick settings | > ISO sensitivity: 100
ISO options | 100 (saved: 100)
ISO options | 200 (saved: 100)
Quick settings | > ISO sensitivity: 100
ISO options | 100 (saved: 100)
ISO options | 100 (saved: 100)'

check 'rmirxq' 'MENU from INFO; info controls do not enter settings from menu' 'Shooting | brightness 0
INFO | ISO 100, EV 0.0
Items | Shooting > Image quality
Shooting | brightness 0'

check 'riesssssmsmxriq' 'ISO clamps at 1600; MENU opens without saving the draft' 'Shooting | brightness 0
INFO | ISO 100, EV 0.0
Quick settings | > ISO sensitivity: 100
ISO options | 100 (saved: 100)
ISO options | 200 (saved: 100)
ISO options | 400 (saved: 100)
ISO options | 800 (saved: 100)
ISO options | 1600 (saved: 100)
ISO options | 1600 (saved: 100)
Items | Shooting > Image quality
Items | Shooting > Image size
Shooting | brightness 0
INFO | ISO 100, EV 0.0
Quick settings | > ISO sensitivity: 100'

check 'riseweweseiq' 'select exposure compensation, then set ISO independently' 'Shooting | brightness 0
INFO | ISO 100, EV 0.0
Quick settings | > ISO sensitivity: 100
Quick settings | > Exposure compensation: 0.0
Exposure compensation options | 0.0 (saved: 0.0)
Exposure compensation options | -0.3 (saved: 0.0)
Quick settings | > Exposure compensation: -0.3
Quick settings | > ISO sensitivity: 100
ISO options | 100 (saved: 100)
ISO options | 200 (saved: 100)
Quick settings | > ISO sensitivity: 200
INFO | ISO 200, EV -0.3'

check 'risesiewxriiq' 'rear i and half-press discard pending exposure compensation' 'Shooting | brightness 0
INFO | ISO 100, EV 0.0
Quick settings | > ISO sensitivity: 100
Quick settings | > Exposure compensation: 0.0
Exposure compensation options | 0.0 (saved: 0.0)
Exposure compensation options | +0.3 (saved: 0.0)
Quick settings | > Exposure compensation: 0.0
Exposure compensation options | 0.0 (saved: 0.0)
Exposure compensation options | -0.3 (saved: 0.0)
Shooting | brightness 0
INFO | ISO 100, EV 0.0
Quick settings | > Exposure compensation: 0.0
INFO | ISO 100, EV 0.0'

check 'riesiiq' 'rear i backs out of ISO without saving it' 'Shooting | brightness 0
INFO | ISO 100, EV 0.0
Quick settings | > ISO sensitivity: 100
ISO options | 100 (saved: 100)
ISO options | 200 (saved: 100)
Quick settings | > ISO sensitivity: 100
INFO | ISO 100, EV 0.0'

check 'rismasddwxrieiq' 'MENU opens from quick settings; half-press cancels and preserves quick focus' 'Shooting | brightness 0
INFO | ISO 100, EV 0.0
Quick settings | > ISO sensitivity: 100
Quick settings | > Exposure compensation: 0.0
Items | Shooting > Image quality
Tabs | Shooting
Tabs | Setup
Items | Setup > Monitor brightness
Options | Monitor brightness: 0 (saved: 0)
Options | Monitor brightness: 1 (saved: 0)
Shooting | brightness 0
INFO | ISO 100, EV 0.0
Quick settings | > Exposure compensation: 0.0
Exposure compensation options | 0.0 (saved: 0.0)
Quick settings | > Exposure compensation: 0.0'
