"""Convert this Lily58 Studio snapshot to a key-only ZMK keymap.

Behavior labels/cell counts checked against ZMK v0.3 definitions.
Raw numeric parameters preserve HID modifiers and packed mouse coordinates.
Studio does not expose encoder bindings or custom behavior definitions.
"""
import json
import re
from pathlib import Path

BEHAVIORS = {
    'Mouse Key Press': ('mkp', 1),
    'mouse_move': ('mmv', 1),
    'mouse_scroll': ('msc', 1),
    'Key Press': ('kp', 1),
    'Key Toggle': ('kt', 1),
    'Momentary Layer': ('mo', 1),
    'Bluetooth': ('bt', 2),
    'External Power': ('ext_power', 1),
    'Studio Unlock': ('studio_unlock', 0),
    'Transparent': ('trans', 0),
}


def export(snapshot):
    details = {item['id']: item for item in snapshot['behaviors']}
    layers = snapshot['keymap']['layers']
    indices = {layer['id']: index for index, layer in enumerate(layers)}
    lines = [
        '/* Extracted read-only from the live Lily58 using ZMK Studio RPC.',
        ' * Numeric parameters preserve exact HID usages, modifier bits and mouse values.',
        ' * Key bindings only: encoder bindings are not exposed by Studio.',
        ' */',
        '#include <behaviors.dtsi>',
        '',
        '/ {',
        '    keymap {',
        '        compatible = "zmk,keymap";',
    ]
    for index, layer in enumerate(layers):
        assert len(layer['bindings']) == 58
        assert re.fullmatch(r'[A-Za-z0-9 _-]+', layer['name'])
        bindings = []
        for binding in layer['bindings']:
            label, cells = BEHAVIORS[details[binding['behavior_id']]['display_name']]
            params = [binding['param1'], binding['param2']]
            assert not any(params[cells:]), 'Nonzero unused parameter'
            if label == 'mo':
                params[0] = indices[params[0]]
            bindings.append('&' + label + ''.join(f' 0x{v:08x}' for v in params[:cells]))
        lines.extend([
            '', f'        layer_{index} {{',
            f'            display-name = "{layer["name"]}";',
            '            bindings = <',
        ])
        start = 0
        for count in (12, 12, 12, 14, 8):
            lines.append('                ' + '  '.join(bindings[start:start + count]))
            start += count
        lines.extend(['            >;', '        };'])
    lines.extend(['    };', '};', ''])
    text = '\n'.join(lines)
    # Decode the emitted cells and round-trip every binding against the device snapshot.
    inverse = {label: name for name, (label, _) in BEHAVIORS.items()}
    blocks = re.findall(r'bindings = <(.*?)>;', text, re.S)
    assert len(blocks) == len(layers)
    total = 0
    for block, layer in zip(blocks, layers):
        parsed = re.findall(r'&([a-z_]+)((?:\s+0x[0-9a-f]+)*)', block)
        assert len(parsed) == len(layer['bindings'])
        for (label, values), original in zip(parsed, layer['bindings']):
            params = [int(value, 16) for value in values.split()]
            params += [0] * (2 - len(params))
            if label == 'mo':
                params[0] = layers[params[0]]['id']
            assert inverse[label] == details[original['behavior_id']]['display_name']
            assert params == [original['param1'], original['param2']]
            total += 1
    return text, total


if __name__ == '__main__':
    base = Path(__file__).resolve().parent
    snapshot = json.loads((base / 'lily58-studio-snapshot.json').read_text())
    text, total = export(snapshot)
    target = base / 'lily58-extracted.keymap'
    with target.open('x') as stream:
        stream.write(text)
    print(f'Created {target}; round-trip verified {total} bindings across {len(snapshot["keymap"]["layers"])} layers')
