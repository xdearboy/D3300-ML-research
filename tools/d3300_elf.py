#!/usr/bin/env python3
"""Export decoded D3300 B firmware to a STATIC-ANALYSIS ELF32 ARM file.

No Nikon code is included with this tool. Output is deliberately a diagnostic
ELF, NEVER a firmware-update image. Nothing here writes to a camera.
"""
import argparse
import struct
from pathlib import Path
from d3300_lab import BASE, analyze, load

TEXT_OFFSET = 0x100
SHSTRTAB = b'\x00.text\x00.shstrtab\x00'
C102_SHA256 = 'c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff'

# Local analysis labels only. Tagged function values encode the entry mode.
# Sizes are deliberately unspecified. A function can contain literal pools
# and branch tables, so do not mark whole ranges as Thumb code.
UI_ENTRIES = (
    (0x90026FF1, 'relay_once'),
    (0x900271A5, 'relay_persistent'),
    (0x900272A7, 'relay_register'),
    (0x90027317, 'relay_signal'),
    (0x90032AFB, 'menu_param_dispatch'),
    (0x9003344F, 'menu_creator_slot_10'),
    (0x90074827, 'firmware_view_slot_2c8'),
    (0x9005FEEB, 'menu_my_mnu_position_factory'),
    (0x9005FF37, 'menu_my_mnu_position_slot_14'),
    (0x90076129, 'menu_top_factory'),
    (0x900766C1, 'top_menu_slot_14'),
    (0x90076DC7, 'top_menu_slot_4c'),
    (0x900791A3, 'menu_lclz_my_menu_extend_factory'),
    (0x900EE2FD, 'guic_task_slot_10'),
    (0x900EEF19, 'guic_view_slot_40'),
    (0x900EF14D, 'guic_view_slot_4c'),
    (0x900EFE0D, 'guic_view_case_04'),
    (0x9012A7B7, 'guic_draw_store_five'),
    (0x9012B869, 'japf_button_slot_04'),
    (0x9012C13B, 'menu_mgr_info_address'),
    (0x9012C71D, 'menu_mgr_info_slot_13c'),
    (0x9012C72B, 'menu_mgr_info_slot_140'),
    (0x9013B91D, 'info_manager_registration'),
    (0x9017A89D, 'reception_copy_dispatch'),
    (0x9019B363, 'camera_version_slot_18'),
    (0x9019B379, 'camera_version_slot_1c'),
    (0x901AA5EF, 'opno_button_slot_08'),
    (0x90225F34, 'relay_veneer_90225f34'),
    (0x90225F3C, 'relay_veneer_90225f3c'),
    (0x90225FB8, 'relay_veneer_90225fb8'),
    (0x90225FD0, 'relay_veneer_90225fd0'),
    (0x90252D9F, 'menu_translate'),
    (0x90254DD5, 'menu_slot_44'),
    (0x90254F37, 'menu_slot_48'),
    (0x902550CD, 'menu_slot_50'),
    (0x90255E57, 'menu_setup_pair'),
    (0x90256209, 'menu_setup_select'),
    (0x90256443, 'menu_slot_1ec'),
    (0x90256AE1, 'menu_slot_27c'),
    (0x9025A85F, 'menu_view_slot_10'),
    (0x9025AD55, 'menu_slot_40'),
    (0x90327549, 'app_button_slot_00'),
    (0x9032754B, 'app_button_slot_04'),
    (0x90338393, 'guide_scene_slot_00'),
    (0x90338395, 'guide_scene_slot_04'),
)


def align4(n):
    return (n + 3) & ~3


def export_elf(data, *, ui_symbols=False):
    info = analyze(data)
    if not info['all_maps_in_bounds']:
        raise ValueError('Decoded B image too small for known D3300 C 1.02 ROM-to-RAM ranges')
    reset = int(info['reset_vector'], 16)
    names_at = TEXT_OFFSET + len(data)
    section_names = SHSTRTAB
    extra_sections = b''
    metadata = b''
    if ui_symbols:
        if info['sha256'] != C102_SHA256:
            raise ValueError('UI labels require the exact decoded C 1.02 B SHA-256')
        section_names += b'.strtab\0.symtab\0'
        strings = bytearray(b'\0')
        symbols = bytearray(16)  # STN_UNDEF
        for value, label in UI_ENTRIES:
            # STB_LOCAL | STT_FUNC, shndx = .text
            symbols.extend(struct.pack('<IIIBBH', len(strings), value, 0, 2, 0, 1))
            strings.extend(label.encode('ascii') + b'\0')
        strings_at = names_at + len(section_names)
        symbols_at = align4(strings_at + len(strings))
        metadata = strings.ljust(symbols_at - strings_at, b'\0') + symbols
        extra_sections = struct.pack('<10I', section_names.index(b'.strtab'), 3, 0, 0,
                                     strings_at, len(strings), 0, 0, 1, 0)
        extra_sections += struct.pack('<10I', section_names.index(b'.symtab'), 2, 0, 0,
                                      symbols_at, len(symbols), 3, len(symbols) // 16, 4, 16)
    shoff = align4(names_at + len(section_names) + len(metadata))
    section_count = 3 + len(extra_sections) // 40
    ident = b'\x7fELF' + bytes([1, 1, 1, 0]) + bytes(8)  # ELF32 LE System V
    # ET_EXEC, ARM EM=40, ELF version 1, Nikon B reset entry, EABI 5
    header = struct.pack('<16sHHIIIIIHHHHHH',
                         ident, 2, 40, 1, reset, 52, shoff, 0x05000000,
                         52, 32, 1, 40, section_count, 2)
    # PT_LOAD: single RX image located at Nikon B-firmware ROM address.
    ph = struct.pack('<IIIIIIII', 1, TEXT_OFFSET, BASE, BASE,
                     len(data), len(data), 5, 0x100)
    empty = bytes(40)
    text_sh = struct.pack('<IIIIIIIIII', 1, 1, 0x6, BASE,
                          TEXT_OFFSET, len(data), 0, 0, 4, 0)
    names_sh = struct.pack('<IIIIIIIIII', 7, 3, 0, 0,
                           names_at, len(section_names), 0, 0, 1, 0)
    result = bytearray(shoff + section_count * 40)
    result[:len(header)] = header
    result[52:52 + 32] = ph
    result[TEXT_OFFSET:TEXT_OFFSET + len(data)] = data
    result[names_at:names_at + len(section_names) + len(metadata)] = section_names + metadata
    result[shoff:] = empty + text_sh + names_sh + extra_sections
    return bytes(result)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('image', help='Decoded b860_102.bin (NOT D3300_0102.bin update)')
    p.add_argument('-o', '--output', required=True, help='Analysis-only .elf destination')
    p.add_argument('--ui-symbols', action='store_true',
                   help='Add local ARM/Thumb entry labels for C 1.02 disassembly (e.g. Zword)')
    a = p.parse_args(argv)
    try:
        source = Path(a.image).resolve()
        target = Path(a.output).resolve()
        if source == target:
            raise ValueError('Input and output must be different files')
        if target.suffix.lower() != '.elf':
            raise ValueError('Output MUST end with .elf (never .bin)')
        if target.exists():
            raise ValueError('Output already exists; refusing to overwrite')
        blob = export_elf(load(source), ui_symbols=a.ui_symbols)
        target.write_bytes(blob)
        print('Wrote static-analysis ELF:', target)
        print('Size:', len(blob), 'bytes; text @ 0x%08X' % BASE)
        print('NOT a Nikon firmware update: DO NOT FLASH IT.')
    except (ValueError, OSError) as e:
        p.exit(2, 'ERROR: %s\n' % e)


if __name__ == '__main__':
    main()
