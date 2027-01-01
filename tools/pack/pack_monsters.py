#!/usr/bin/env python3
"""Combat data and art -> assets/monsters.bin + monster/projectile/buff sheets, read by src/game/combat/monsters.c,
buffs.c and combat.c.

monsters.bin "MON1": a text blob after the 4-byte magic, one record per line, fields split by TAB:
  M  name  raw Data/Monsters value ('/'-separated, as the game parses it)
  B  id  is_debuff(0/1)  glow (name or "")  duration  max_duration  icon_texture  icon_index  18 effects
     (space separated, objects.h BUFF_* order)  display-name string key or text
  Q  key  count  reward qualified id or ""  targets (comma separated)  display-name string key  reward flag
     reward mail  reward dialogue  reward dialogue flag (each "" when null)  price in the guild's shop once collected (-1 = not sold)
  E  Mine|Hospital|DesertFestival|IslandSouth  Data/Events/<loc>:PlayerKilled script (the wake-up messages the death sequence shows)
  S  Gil:Snoring|Gil:ComeBackLater  Characters/Dialogue/Gil text (not in strings.bin)

Sheets (encode() of pack_texture, all <= 512 px):
  mon_<name>.stx  every Characters/Monsters/*.png (name lowercased, spaces -> '_', '_dangerous' kept)
  projectiles.stx TileSheets/Projectiles   buffsicons.stx TileSheets/BuffsIcons   cursors2.stx LooseSprites/Cursors2
usage: pack_monsters.py [staging_dir] [assets_dir]"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

EFFECTS = ['CombatLevel', 'FarmingLevel', 'FishingLevel', 'MiningLevel', 'LuckLevel', 'ForagingLevel',
           'MaxStamina', 'MagneticRadius', 'Speed', 'Defense', 'Attack', 'AttackMultiplier', 'Immunity',
           'KnockbackMultiplier', 'WeaponSpeedMultiplier', 'CriticalChanceMultiplier',
           'CriticalPowerMultiplier', 'WeaponPrecisionMultiplier']


def clean(s):
    return '' if s is None else str(s).replace('\t', ' ').replace('\n', '^')


def tokenkey(s):
    """'[LocalizedText Strings\\Locations:Key]' -> 'Strings/Locations:Key' (strings.bin keys); else the text."""
    if not s:
        return ''
    m = re.match(r'^\[LocalizedText (\S+?)\]$', s.strip())
    if not m:
        return s
    k = m.group(1).replace('\\\\', '/').replace('\\', '/')
    return k[len('Strings/'):] if k.startswith('Strings/') else k


def num(v):
    f = float(v or 0)
    return str(int(f)) if f == int(f) else repr(f)


def build(data):
    out = []
    for name, raw in json.loads((data / 'Monsters.json').read_text(encoding='utf-8')).items():
        out.append(f'M\t{clean(name)}\t{clean(raw)}')
    for key, b in json.loads((data / 'Buffs.json').read_text(encoding='utf-8')).items():
        eff = b.get('Effects') or {}
        out.append('\t'.join(['B', key, '1' if b.get('IsDebuff') else '0', clean(b.get('GlowColor')),
                              str(b.get('Duration') or 0), str(b.get('MaxDuration') or -1),
                              clean(b.get('IconTexture')), str(b.get('IconSpriteIndex') or 0),
                              ' '.join(num(eff.get(e)) for e in EFFECTS), clean(tokenkey(b.get('DisplayName'))),
                              clean(tokenkey(b.get('Description')))]))
    for key, q in json.loads((data / 'MonsterSlayerQuests.json').read_text(encoding='utf-8')).items():
        out.append('\t'.join(['Q', key, str(q['Count']), clean(q.get('RewardItemId')),
                              ','.join(q.get('Targets') or []), clean(tokenkey(q.get('DisplayName'))),
                              clean(q.get('RewardFlag')), clean(q.get('RewardMail')),
                              clean(tokenkey(q.get('RewardDialogue'))), clean(q.get('RewardDialogueFlag')), str(q.get('RewardItemPrice', -1))]))
    for loc in ('Mine', 'Hospital', 'DesertFestival', 'IslandSouth'):
        ev = json.loads((data / 'Events' / f'{loc}.json').read_text(encoding='utf-8'))
        out.append(f'E\t{loc}\t{clean(ev["PlayerKilled"])}')
    gil = stg_dialogue(data.parent / 'Characters/Dialogue/Gil.json')
    for k in ('Snoring', 'ComeBackLater'):
        out.append(f'S\tGil:{k}\t{clean(gil.get(k))}')
    return ('\n'.join(out) + '\n').encode('utf-8')


def stg_dialogue(f):
    return json.loads(f.read_text(encoding='utf-8'))


def sheet_name(png):
    return 'mon_' + png.stem.lower().replace(' ', '_') + '.stx'


def main(stg, dst):
    stg, dst = Path(stg), Path(dst)
    data = stg / 'data/Data'
    from pack_texture import encode
    from PIL import Image
    written = []
    p = dst / 'monsters.bin'
    p.write_bytes(b'MON1' + build(data))
    written.append(p)
    jobs = [(png, sheet_name(png)) for png in sorted((stg / 'art/Characters/Monsters').glob('*.png'))]
    jobs += [(stg / 'art/TileSheets/Projectiles.png', 'projectiles.stx'),
             (stg / 'art/TileSheets/BuffsIcons.png', 'buffsicons.stx'),
             (stg / 'art/LooseSprites/Cursors2.png', 'cursors2.stx')]
    for src, name in jobs:
        im = Image.open(src).convert('RGBA')
        assert im.width <= 512 and im.height <= 512, src
        b, _ = encode(im)
        (dst / name).write_bytes(b)
        written.append(dst / name)
    print(f'pack_monsters: monsters.bin + {len(jobs)} sheets')
    return written


if __name__ == '__main__':
    assert tokenkey('[LocalizedText Strings\\Locations:AdventureGuild_KillList_Slimes]') == \
        'Locations:AdventureGuild_KillList_Slimes'
    assert sheet_name(Path('a/Green Slime_dangerous.png')) == 'mon_green_slime_dangerous.stx'
    root = Path(__file__).resolve().parents[2]
    a = sys.argv[1:]
    main(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets')
