#!/usr/bin/env python3
"""Every Strings/*.json (plus Data/ExtraDialogue, Data/TV, Data/Quests, Data/Achievements, Data/MuseumRewards and the festivals' place and hours) -> assets/strings.bin, read on demand by src/game/core/strings.c.
  "STR1" | u32 n | n x { u32 hash, u32 file offset } sorted by hash | NUL-terminated UTF-8 texts
Key = "<Table>:<name>" ("Locations:SeedShop_Yoba", "Data/ExtraDialogue:..."), hashed with FNV-1a (a clash is an error here).
usage: pack_strings.py [staging_dir] [assets_dir]"""
import json, struct, sys
from pathlib import Path


def fnv(s):
    h = 2166136261
    for b in s.encode():
        h = (h ^ b) * 16777619 & 0xFFFFFFFF
    return h


def tables(stg):
    d = Path(stg) / 'data'
    for f in sorted((d / 'Strings').rglob('*.json')):
        yield f.relative_to(d / 'Strings').as_posix().removesuffix('.json'), f
    yield 'Data/ExtraDialogue', d / 'Data/ExtraDialogue.json'
    yield 'Data/EngagementDialogue', d / 'Data/EngagementDialogue.json'
    for tv in ('CookingChannel', 'TipChannel'):
        yield f'Data/TV/{tv}', d / f'Data/TV/{tv}.json'
    for f in sorted((d / 'Data/Festivals').glob('*[0-9].json')):
        yield f'Data/Festivals/{f.stem}', f      # only "conditions"
    yield 'Data/IncomingPhoneCalls', d / 'Data/IncomingPhoneCalls.json'   # see phone_row
    yield 'Data/Quests', d / 'Data/Quests.json'
    yield 'Data/Achievements', d / 'Data/Achievements.json'
    yield 'Data/Crops', d / 'Data/Crops.json'   # only which harvests count for the two shipping achievements
    yield 'Data/MuseumRewards', d / 'Data/MuseumRewards.json'   # by position; see museum_row
    yield 'Data/MonsterNames', d / 'Data/Monsters.json'   # only each row's display name


def museum_row(name, r):
    """id/item or -/count/special/recipe/flag/action or -/n tag count..."""
    acts = r['RewardActions'] or []
    assert len(acts) < 2, name
    return '/'.join([name, r['RewardItemId'] or '-', str(r['RewardItemCount']), str(int(r['RewardItemIsSpecial'])), str(int(r['RewardItemIsRecipe'])),
                     str(int(r['FlagOnCompletion'])), acts[0] if acts else '-'] + [f"{t['Tag']} {t['Count']}" for t in r['TargetContextTags']])


def phone_row(name, r):
    """npc|portrait|name|text|split|max|trigger|ring|ignore chance (phone.c)"""
    row = [r['FromNpc'], (r['FromPortrait'] or '').replace('\\', '/').split('/')[-1], r['FromDisplayName'], r['Dialogue'], r['SimpleDialogueSplitBy'],
           r['MaxCalls'], r['TriggerCondition'], r['RingCondition'], int(r['IgnoreBaseChance'])]
    row = ['' if v is None else str(v) for v in row]
    assert not any('|' in v for v in row), name
    return '|'.join(row)


def pack(stg, out):
    seen = {}
    for name, f in tables(stg):
        t = json.loads(f.read_text(encoding='utf-8'))
        if name == 'credits':   # a list
            t = {str(i): v for i, v in enumerate(t)}
        if name == 'Data/Crops':   # Stats.checkForShippingAchievements
            t = {k: ' '.join(c['HarvestItemId'] for c in t.values() if c['CountFor' + k]) for k in ('Polyculture', 'Monoculture')}
        if name == 'Data/MuseumRewards':
            t = {str(i): museum_row(k, r) for i, (k, r) in enumerate(t.items())}
        if name == 'Data/IncomingPhoneCalls':
            t = {k: phone_row(k, r) for k, r in t.items()}
        for k, v in (t.items() if isinstance(t, dict) else ()):
            if not isinstance(v, str):
                continue
            if name.startswith('Data/Festivals/') and k != 'conditions':
                continue
            if name == 'Data/MonsterNames':
                v = v.split('/')[-1]
            key = f'{name}:{k}'
            h = fnv(key)
            if h in seen:
                raise ValueError(f'hash clash: {key} and {seen[h][0]}')
            seen[h] = (key, v)
    texts, where, pool, at = bytearray(), {}, [], 8 + 8 * len(seen)
    for h in sorted(seen):
        v = seen[h][1]
        if v not in where:
            where[v] = at + len(texts)
            texts += v.encode() + b'\0'
        pool.append(struct.pack('<II', h, where[v]))
    p = Path(out) / 'strings.bin'
    p.write_bytes(b'STR1' + struct.pack('<I', len(seen)) + b''.join(pool) + texts)
    return [p]


if __name__ == '__main__':
    root, a = Path(__file__).resolve().parents[2], sys.argv[1:]
    for f in pack(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets'):
        print(f, f.stat().st_size, 'bytes')
