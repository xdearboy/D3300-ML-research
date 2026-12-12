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
