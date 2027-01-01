#!/usr/bin/env python3
"""Data/Locations forage + artifact spots -> assets/locations.bin (src/game/world/locdata.c).

  "SLO1", u16 nloc, u16 nart
  nloc x { char name[24]; u8 min, max, cap, nforage, nspot; f32 clay;
           nforage x { u16 id; f32 chance; u8 season (255 any), cond; }
           nspot   x { u8 kind, cond, min, max, flags (1 one debris per drop, 2 continue, 4 generous hoe); u16 id[3]; f32 chance; } }
  nart x { u16 id; u8 loc index; f32 chance }        Objects ArtifactSpotChances, Type Arch, data order

Spots are sorted by Precedence (stable), Default's merged in, as digUpArtifactSpot orders them. Default's
entries are repeated per location; "Farm" is Farm_Standard (the only farm type in the port).
usage: pack_locations.py [staging_dir] [assets_dir]"""
import json, struct, sys
from pathlib import Path

# condition strings -> COND_* in locdata.h. A condition not listed here fails the build instead of being ignored.
CONDS = {
    None: 0, 'LOCATION_SEASON Here spring summer fall': 1, 'LOCATION_SEASON Here summer fall winter': 2,
    '!PLAYER_LOCATION_NAME Current Farm': 3, 'LOCATION_SEASON Here Winter, RANDOM 0.4': 4, 'LOCATION_SEASON Here Winter': 5,
    'PLAYER_SPECIAL_ORDER_RULE_ACTIVE Current DROP_QI_BEANS': 6,
    'LOCATION_SEASON Here Spring, !PLAYER_LOCATION_NAME Current Beach': 7, 'PLAYER_HAS_MAIL Host guntherBones': 8,
    '!PLAYER_HAS_MAIL Host guntherBones, PLAYER_SPECIAL_ORDER_ACTIVE Current Gunther': 9, 'DAYS_PLAYED 28': 10,
    'PLAYER_HAS_MAIL Current islandNorthCaveOpened': 11, 'IS_ISLAND_NORTH_BRIDGE_FIXED': 12,
}
KINDS = {'LOST_BOOK_OR_ITEM': 1, 'RANDOM_ARTIFACT_FOR_DIG_SPOT': 2, 'SECRET_NOTE_OR_ITEM': 3}   # 0 = item, id = the alternative


def pack(stg, out):
    data = Path(stg) / 'data/Data'
    locs = json.loads((data / 'Locations.json').read_text(encoding='utf-8'))
    objs = json.loads((data / 'Objects.json').read_text(encoding='utf-8'))
    sid = json.loads((Path(out) / 'objects.ids.json').read_text(encoding='utf-8'))

    def oid(q):
        assert q.startswith('(O)'), q
        return int(q[3:]) if q[3:].isdigit() else sid[q[3:]]

    names = sorted((('Farm' if k == 'Farm_Standard' else k), v) for k, v in locs.items()
                   if k != 'Default' and (not k.startswith('Farm_') or k == 'Farm_Standard'))
    base = locs['Default']
    b = bytearray()
    for name, v in names:
        forage = (base.get('Forage') or []) + (v.get('Forage') or [])
        spots = sorted((base.get('ArtifactSpots') or []) + (v.get('ArtifactSpots') or []), key=lambda s: s['Precedence'])
        assert len(name) < 24, name
        b += struct.pack('<24s5Bf', name.encode(), v['MinDailyForageSpawn'], v['MaxDailyForageSpawn'], v['MaxSpawnedForageAtOnce'],
                         len(forage), len(spots), v['ChanceForClay'])
        for f in forage:
            assert f['MinStack'] == -1 and f['MaxStack'] == -1 and f['Quality'] == -1
            b += struct.pack('<HfBB', oid(f['ItemId']), f['Chance'], 255 if f['Season'] is None else f['Season'], CONDS[f['Condition']])
        for s in spots:
            ids, kind = s.get('RandomItemId') or [s['ItemId']], 0
            word = ids[0].split(' ')
            if word[0] in KINDS:
                kind, ids = KINDS[word[0]], word[1:]
            ids = ([oid(i) for i in ids] + [0, 0, 0])[:3]
            b += struct.pack('<5B3Hf', kind, CONDS[s['Condition']], max(1, s['MinStack']), max(1, s['MinStack'], s['MaxStack']),
                             s['OneDebrisPerDrop'] | s['ContinueOnDrop'] << 1 | s['ApplyGenerousEnchantment'] << 2, *ids, s['Chance'])
    index = [n for n, _ in names]
    arts = [(oid('(O)' + k), index.index(l), c) for k, o in objs.items() if o['Type'] == 'Arch'
            for l, c in (o.get('ArtifactSpotChances') or {}).items() if l in index]
    b = struct.pack('<4sHH', b'SLO1', len(names), len(arts)) + b + b''.join(struct.pack('<HBf', *a) for a in arts)
    (Path(out) / 'locations.bin').write_bytes(b)
    print(f'locations.bin: {len(names)} locations, {len(arts)} artifact chances, {len(b)} bytes')


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    a = sys.argv[1:]
    pack(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets')
