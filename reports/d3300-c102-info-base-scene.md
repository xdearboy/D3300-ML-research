# The base INFO scene is descriptor 98, not the conditional popup

On exact C1.02 component B, baseline setup `0x901FB010..0x901FB014`
sets descriptor 98 in the view request. At `0x901FB1B4`, the stock call
goes to `CGUICView+0x34` (`0x900EEAE6`), which copies it at
`0x900EEB4E..0x900EEB50`. The conditional child route at `0x901FB220`
is later in the same code. This is static call order, not measured camera
execution or scheduling.

The base's descriptor row is `0x91254544`. Its seven 16-byte state
records begin at `0x9124983C`. State 0/event 0's encoded sequence is
`0023 0025 00EC E005`. States 1–6 all have default graphics group zero,
but `0x91632BCC` inspects the state override records: property 512 or
513, three value/group pairs per state. The ordinary R/W object field
at +628 indexes the appropriate 28-byte property slot (+16 is the value).
The two property IDs come from the actual descriptor's `0x9123F778`
resource table, not a host-created lookup table.

In a guarded host object, unmodified ARM instructions return all 18
correct group selections (51–90 instructions) and give zero for all six
controls where only the other property has a matching value. The
values and current state are initialized by this fixture; it does not
recreate how a cold camera writes either property.

The six resulting groups are `0x1B0/0x1B1/0x216/0x217/0x21A/0x21B`.
Their phase-0 template commands select `ScrPSD_Screen` and `Screen01`
from the firmware's Boot-provided template table `0x9102A814`.
`ScrPSD_Screen` uses the same actual asset at `0x90B8D816` (79,533
bytes) for all six. Its length-prefixed stock object names include
`GR_G_ISO` at `0x90B8E6CB` and `TXT_Err_Popup` at `0x90B8FDF6`.
These are exact file references, not visual re-creation; the particular
caption assigned to that object and its rendered rectangle are not
yet established.

By contrast, predicate child 278/group `0x16C`, used in the earlier
GPU background and command-ring proofs, uses template 349
(`0x9102E410`), metadata `0x91029AA0` with +24=`0x91572378`,
whose stock name is `ScrPopUp`. Those real GPU command proofs apply to a
conditional INFO popup, not the full ISO/shutter screen.

The numeric GUI descriptor and locale resource IDs are separate domains.
For example, the descriptor-98 object and the separately proven
localized no-lens string (resource 150) cannot be linked by their
resource declarations alone. Cold first-visible sequence, layout
renderer, GPU pixels and physical LCD remain outside this checkpoint.

```sh
python3 -B tools/d3300_unicorn_info_base_scene.py "$STOCK_B" \
  | diff -u reports/verified-info-base-scene.json -
```
