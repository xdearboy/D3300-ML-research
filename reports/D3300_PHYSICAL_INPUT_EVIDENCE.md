# D3300 physical input evidence

Checked against stock C 1.02 and publicly documented hardware on 2026-12-12.
The firmware paths below identify candidate functions, not physical wiring.

## Independently observed

- The [Nikon reference manual](https://download.nikonimglib.com/archive2/E7vrv00ZwHJt02sHgtZ15XIHOb30/D3300RM_%28En%2903.pdf) distinguishes MENU, OK, top INFO, and rear i (PDF pp. 21, 23). In ordinary Live View, top INFO cycles display overlays while rear i opens settings; available settings depend on the display mode (pp. 170–171).
- The [Full Spectrum UK teardown photograph](https://fullspectrumuk.com/wp-content/uploads/2025/07/converting-nikon-D3300-to-astro-005.jpg) shows a Toshiba TMP19A44FEXBG on one photographed D3300. The [Toshiba datasheet, rev. 1.4, section 2.2](https://toshiba-semicon-storage.com/info/TMP19A44FEXBG_datasheet_ja_20130319.pdf?did=2462&prodName=TMP19A44FEXBG#page=17) lists the package ball coordinates below. They are neither Nikon net names nor ribbon connector pin numbers. Alternate KEY functions do not imply that Nikon uses a key matrix.
- The [rear-cover photograph](https://i.ebayimg.com/images/g/DgYAAOSwCyZfzi9~/s-l1600.webp) and [separate FPC photograph](https://i.ebayimg.com/images/g/vksAAOSwjn9ZjXB8/s-l1600.jpg) show the flex and exposed traces, but not a continuous path from switch to package. The previously noted `CINDY089809` is a seller watermark, not a component identifier; it also appears on [unrelated sensor imagery](https://www.ebay.com/itm/253089802337).
- The [Nikon US Self Service Repair catalogue](https://ssr.downloadcenter.nikonimglib.com/en_US/) and its public [category](https://ssr.downloadcenter.nikonimglib.com/en_US/0/product_data.xml) and [search](https://ssr.downloadcenter.nikonimglib.com/en_US/1/product_data.xml) indexes do not list D3300. This rules out that catalogue as a source on the check date, not the existence of a schematic elsewhere.

## Candidates, not a physical keymap

| Case | A GPIO / package ball | B raw event | Firmware behavior |
| --- | --- | --- | --- |
| MENU | PG3 / K15 | 0x05 | [Menu activation](b-menu-candidate-comparison.md) |
| OK | PG0 / L14 | 0x15 | [Confirmation and focus-center behavior](a-b-confirm-discriminators.md) |
| Top INFO | PG6 / J15 | 0x01 | [Display cycle](b-info-buttons.md) |
| Rear i | PC0 / M1 | 0x0A | [Settings activation](b-info-buttons.md) |
| Alternative considered for MENU | PE3 / C8 | 0x0B | [Different behavior in the same Info/Live View states](b-menu-candidate-comparison.md) |

Physical validation: **0/4** candidates confirmed or refuted. Stock footage can
test whether a labelled button produces the expected screen behavior, not
whether it reaches a particular ball. For electrical attribution, require
revision-matched board documentation or an independent, already available
correlated record that identifies both the switch and input. Preserve
alternative sources when analyzing firmware routes; matching UI behavior alone
does not exclude aliases.
