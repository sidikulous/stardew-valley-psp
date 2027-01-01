#!/usr/bin/env python3
"""Villagers: Data/Characters + NPCGiftTastes, their dialogue/schedule/animation texts, per-map NPC navigation and
the warp-graph routes, walking sheets and the emote sheet -> assets/ (read by src/game/people/npc*.c, dialogue.c, friends.c).

  npc.bin   (Bin "NPC1", tools/pack/ids.py frame; src/game/people/npc.c npc_data_load):
    u16 n, then per Data/Characters entry in data order:
      str name, str display (static tokens resolved), u8 birth_season (0xFF none), u8 birth_day, str home_region,
      u8 language, u8 gender, u8 age, u8 manner, u8 anxiety, u8 optimism, u8 romanceable, str love_interest,
      u8 calendar, u8 social_tab, str can_socialize (GSQ), u8 can_receive_gifts, u8 can_greet,
      opt_bool can_comment_shop, str can_visit_island (GSQ), opt_bool intro_quest, str item_delivery (GSQ),
      u8 perfection, str unlock (GSQ), u8 spawn_if_missing, str texture_name,
      u16 nhome { str id, str condition, str location, i16 x, i16 y, u8 dir (0 up 1 right 2 down 3 left) },
      u16 nappear { str id, str condition, u8 season (0xFF any), u8 indoors, u8 outdoors, str portrait, str sprite,
                    u8 island, i32 precedence, i32 weight },
      u8 size_w, u8 size_h, u8 breather, i16 chest x,y,w,h (w -1 = null), i16 chest_pos x,y (0x7FFF null),
      u8 shadow_visible (Shadow?.Visible ?? true), i16 shadow off x,y, f32 shadow scale,
      i16 emote off x,y, i16 mug x,y,w,h (w -1 = null), u8 nshake + u8 each (ShakePortraits),
      i32 dumpster_effect, i32 dumpster_emote (INT_NULL), str spouse_jealousy (GSQ), i32 jealousy_change,
      strmap friends_and_family (name -> relation text, resolved),
      str HiddenProfileEmoteSound, i32 duration (-1), i32 start frame (-1), i32 frame count, f32 frame ms
    then gift tastes: 5 universal lists (Love, Like, Neutral, Dislike, Hate) as taste lists, then u16 n per-NPC
      { str name, 5 x { str text, taste list } } in NPCGiftTastes order, levels love/like/dislike/hate/neutral
      (the file's field order 0/2/4/6/8). taste list = u16 n + { str token, u8 kind, u16 id } (kind/id: the token
      resolved as ItemRegistry.GetData would, 0/0 when it isn't an item id).
  npctext.bin  ("STR1", the strings.bin layout, src/game/people/npcdata.c): keys
      "<file>:<key>"           Characters/Dialogue/<file>.json  (Abigail, rainy, MarriageDialogueAbigail, ...)
      "sched/<Name>:<key>"     Characters/schedules/<Name>.json, key lowercased (the game's lookups ignore case)
      "sched/<Name>"           that file's keys, one a line (the file exists)
      "dlg/<Name>"             that sheet's keys, one a line (Characters/Dialogue/<Name>.json exists)
      "size:<sheet>"           "<w> <h>" of chr_<sheet>.stx
      "psize:<stem>"           "<w> <h>" of Portraits/<stem>.png (port_<stem>.stx)
      "anim:<key>"             Data/animationDescriptions
  nav.bin   (Bin "NAV1", src/game/people/npc_path.c): see pack_nav().
  chr_<sheet>.stx   every Characters/<sheet>.png a villager can wear (TextureName/Name, its _Beach/appearance sheets)
  emotes.stx        TileSheets/emotes
  npcui.stx         LooseSprites/Cursors_1_6 470,447 42x33 (the DialogueBox question mark)
  mugs.stx          every villager's mugshot (getMugShotSourceRect) 16x24, 16 a row in npc.bin order
  profbg.stx        LooseSprites/daybg | nightbg, each scaled to 48x72 (the ProfileMenu backdrop)
usage: pack_npc.py [staging_dir] [assets_dir]"""
import json, re, struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ids import Db, Bin, INT_NULL          # noqa: E402
from pack_strings import fnv               # noqa: E402
from pack_texture import stx_bytes, PAGE   # noqa: E402

DIRS = {'up': 0, 'right': 1, 'down': 2, 'left': 3}
TASTE_ORDER = ['Universal_Love', 'Universal_Like', 'Universal_Neutral', 'Universal_Dislike', 'Universal_Hate']


def i16(v): return max(-32768, min(32767, int(v)))


def taste_list(b, tokens, db):
    toks = [t for t in tokens.split(' ') if t]   # ArgUtility.SplitBySpace drops empties
    b.u16(len(toks))
    for t in toks:
        r = None if t.startswith('-') else db.resolve(t)
        b.str(t).u8(r[0] if r else 0).u16(r[1] if r else 0)


def pack_characters(stg, db):
    chars = db.data('Data/Characters')
    b = Bin('NPC1')
    b.u16(len(chars))
    for name, c in chars.items():
        b.str(name).str(db.text(c.get('DisplayName')))
        bs = c.get('BirthSeason')
        b.u8(0xFF if bs is None else bs).u8(c.get('BirthDay') or 0).str(c.get('HomeRegion'))
        b.u8(c['Language']).u8(c['Gender']).u8(c['Age']).u8(c['Manner']).u8(c['SocialAnxiety']).u8(c['Optimism'])
        b.bool(c['CanBeRomanced']).str(c.get('LoveInterest')).u8(c['Calendar']).u8(c['SocialTab'])
        b.str(c.get('CanSocialize')).bool(c['CanReceiveGifts']).bool(c['CanGreetNearbyCharacters'])
        b.opt_bool(c.get('CanCommentOnPurchasedShopItems')).str(c.get('CanVisitIsland'))
        b.opt_bool(c.get('IntroductionsQuest')).str(c.get('ItemDeliveryQuests'))
        b.bool(c['PerfectionScore']).str(c.get('UnlockConditions')).bool(c['SpawnIfMissing']).str(c.get('TextureName'))
        homes = c.get('Home') or []
        b.u16(len(homes))
        for h in homes:
            b.str(h['Id']).str(h.get('Condition')).str(h['Location']).i16(h['Tile']['x']).i16(h['Tile']['y'])
            b.u8(DIRS.get((h.get('Direction') or 'up').lower(), 0))
        ap = c.get('Appearance') or []
        b.u16(len(ap))
        for a in ap:
            s = a.get('Season')
            b.str(a['Id']).str(a.get('Condition')).u8(0xFF if s is None else s).bool(a['Indoors']).bool(a['Outdoors'])
            b.str(a.get('Portrait')).str(a.get('Sprite')).bool(a['IsIslandAttire']).i32(a['Precedence']).i32(a['Weight'])
        sz = c.get('Size') or {'x': 16, 'y': 32}
        b.u8(sz['x']).u8(sz['y']).bool(c['Breather'])
        r = c.get('BreathChestRect')
        for v in ((r['x'], r['y'], r['width'], r['height']) if r else (0, 0, -1, 0)): b.i16(v)
        p = c.get('BreathChestPosition')
        b.i16(p['x'] if p else 0x7FFF).i16(p['y'] if p else 0x7FFF)
        sh = c.get('Shadow')
        b.bool(sh['Visible'] if sh else True)
        b.i16(sh['Offset']['x'] if sh else 0).i16(sh['Offset']['y'] if sh else 0).f32(sh['Scale'] if sh else 1.0)
        eo = c.get('EmoteOffset') or {'x': 0, 'y': 0}
        b.i16(eo['x']).i16(eo['y'])
        m = c.get('MugShotSourceRect')
        for v in ((m['x'], m['y'], m['width'], m['height']) if m else (0, 0, -1, 0)): b.i16(v)
        sp = c.get('ShakePortraits') or []
        b.u8(len(sp))
        for v in sp: b.u8(v)
        b.i32(c.get('DumpsterDiveFriendshipEffect', -25))
        de = c.get('DumpsterDiveEmote')
        b.i32(INT_NULL if de is None else de)
        b.str(c.get('SpouseGiftJealousy')).i32(c.get('SpouseGiftJealousyFriendshipChange', -30))
        b.strmap({k: db.text(v) for k, v in (c.get('FriendsAndFamily') or {}).items()})
        b.str(c.get('HiddenProfileEmoteSound')).i32(c.get('HiddenProfileEmoteDuration', -1))
        b.i32(c.get('HiddenProfileEmoteStartFrame', -1)).i32(c.get('HiddenProfileEmoteFrameCount', 1)).f32(c.get('HiddenProfileEmoteFrameDuration', 200))
    gt = db.data('Data/NPCGiftTastes')
    for k in TASTE_ORDER:
        taste_list(b, gt[k], db)
    per = [k for k in gt if not k.startswith('Universal_')]
    b.u16(len(per))
    for k in per:
        f = gt[k].split('/')
        f += [''] * (10 - len(f))
        b.str(k)
        for lv in (0, 2, 4, 6, 8):
            b.str(f[lv])
            taste_list(b, f[lv + 1], db)
    return b.bytes()


def pack_texts(stg, extra=()):
    d = Path(stg) / 'data'
    seen = {}

    def add(key, v):
        h = fnv(key)
        if h in seen and seen[h][0] != key:
            raise ValueError(f'hash clash: {key} and {seen[h][0]}')
        seen[h] = (key, v)

    for f in sorted((d / 'Characters/Dialogue').glob('*.json')):
        dj = json.loads(f.read_text(encoding='utf-8'))
        add(f'dlg/{f.stem}', '\n'.join(k for k, v in dj.items() if isinstance(v, str)))   # the sheet exists; its keys
        for k, v in dj.items():
            if isinstance(v, str): add(f'{f.stem}:{k}', v)
    for f in sorted((d / 'Characters/schedules').glob('*.json')):
        sj = json.loads(f.read_text(encoding='utf-8'))
        add(f'sched/{f.stem}', '\n'.join(k for k, v in sj.items() if isinstance(v, str)))   # the file exists; its keys
        for k, v in sj.items():
            if isinstance(v, str): add(f'sched/{f.stem}:{k.lower()}', v)
    for k, v in json.loads((d / 'Data/animationDescriptions.json').read_text(encoding='utf-8')).items():
        add(f'anim:{k}', v)
    for k, v in extra:
        add(k, v)
    texts, where, idx, at = bytearray(), {}, [], 8 + 8 * len(seen)
    for h in sorted(seen):
        v = seen[h][1]
        if v not in where:
            where[v] = at + len(texts)
            texts += v.encode() + b'\0'
        idx.append(struct.pack('<II', h, where[v]))
    return b'STR1' + struct.pack('<I', len(seen)) + b''.join(idx) + texts


# ---- navigation -------------------------------------------------------------------------------------------
# per-tile flags (src/game/people/npc_path.h NAV_*)
NAV_SCHED_BLOCK = 1      # PathFindController.isPositionImpassableForNPCSchedule, static part (Buildings/NoPath/warp)
NAV_TERRAIN_SHIFT = 1    # 3 bits: Back "Type" 0 none 1 grass 2 dirt 3 wood 4 stone
NAV_BACK_PASSABLE = 16   # Back tile has "Passable" (index or cell): blocks walking (isCollidingPosition)
NAV_TEMP_BARRIER = 32    # Back cell "TemporaryBarrier"
NAV_NPC_BARRIER = 64     # Back cell "NPCBarrier"
NAV_BLD_SOLID = 128      # Buildings tile an NPC without a controller collides with
NAV_DOOR = 256           # Buildings cell "Action" on an interior door (map "Doors"): openDoor
NAV_TILE_BLOCK = 512     # !isTilePassable (Back index Passable, or Buildings tile without index Shadow/Passable)
NAV_WATER = 1024         # Back "Water" (doesTileHaveProperty)
TERRAIN = {'grass': 1, 'dirt': 2, 'wood': 3, 'stone': 4}


def nav_locations(db, maps):
    """Game1.locations that have a map here: Data/Locations CreateOnLoad entries (the Farm and its buildings,
    the mines are not navigated by villagers)."""
    out = []
    for name, d in db.data('Data/Locations').items():
        c = d.get('CreateOnLoad') or {}
        mp = c.get('MapPath')
        if not mp:
            continue
        f = maps / (mp.replace('\\', '/').split('/')[-1] + '.map.json')
        out.append((name, f, bool(d.get('ExcludeFromNpcPathfinding'))))
    return out


def load_nav(name, f, textures):
    from pack_map import load_map, prop_str, parse_warps
    md = load_map(f, textures)
    w, h = md['w'], md['h']
    L = {l['id']: l for l in md['layers']}

    def cell(lid, i):
        l = L.get(lid)
        if not l: return None, {}, {}
        c = l['cells'][i]
        if c is None and i in l['anims']:
            c = l['anims'][i][1][0]
        if c is None: return None, {}, {}
        return c, md['sheets'][c[0]]['idx'].get(c[1], {}), l['props'].get(i, {})

    warps = parse_warps(md['mapProps'])
    warp_at = {(x, y) for x, y, *_ in warps}
    dt = prop_str(md['mapProps'].get('Doors', '')).split()
    doors_map = {(int(dt[k]), int(dt[k + 1])) for k in range(0, len(dt) - 3, 4)}
    flags, doors = [0] * (w * h), []
    for y in range(h):
        for x in range(w):
            i = y * w + x
            bc, bidx, bcell = cell('Back', i)
            uc, uidx, ucell = cell('Buildings', i)
            fl = 0

            def has(idx, cp, k): return k in cp or k in idx
            if uc is not None:
                act = uidx.get('Action', ucell.get('Action'))
                if act is not None:
                    act = prop_str(act)
                    if act.startswith('LockedDoorWarp') or ('Door' not in act and 'Passable' not in act):
                        fl |= NAV_SCHED_BLOCK
                elif not has(uidx, ucell, 'Passable') and not has(uidx, ucell, 'NPCPassable'):
                    fl |= NAV_SCHED_BLOCK
                if ('Shadow' not in uidx and 'Passable' not in uidx and 'Passable' not in ucell
                        and 'NPCPassable' not in uidx and 'NPCPassable' not in ucell and 'Action' not in ucell):
                    fl |= NAV_BLD_SOLID
                if 'Action' in ucell and (x, y) in doors_map:
                    fl |= NAV_DOOR
                if 'Shadow' not in uidx and 'Passable' not in uidx:
                    fl |= NAV_TILE_BLOCK
                a = ucell.get('Action')
                if a is not None and 'Warp' in prop_str(a):
                    doors.append((x, y, prop_str(a)))
            if bc is not None:
                if has(bidx, bcell, 'NoPath'): fl |= NAV_SCHED_BLOCK
                t = bcell.get('Type', bidx.get('Type'))
                if t is not None: fl |= TERRAIN.get(prop_str(t).lower(), 0) << NAV_TERRAIN_SHIFT
                if has(bidx, bcell, 'Passable'): fl |= NAV_BACK_PASSABLE
                if 'Passable' in bidx: fl |= NAV_TILE_BLOCK
                if 'TemporaryBarrier' in bcell: fl |= NAV_TEMP_BARRIER
                if 'NPCBarrier' in bcell: fl |= NAV_NPC_BARRIER
                if has(bidx, bcell, 'Water'): fl |= NAV_WATER
            if (x, y) in warp_at: fl |= NAV_SCHED_BLOCK
            flags[i] = fl
    return dict(name=name, w=w, h=h, flags=flags, warps=warps, doors=doors)


def door_target(name, x, y, act):
    """GameLocation.updateDoors: the location a door tile leads to (None = not a door)"""
    a = act.split(' ')
    t = a[0]
    if t == 'WarpBoatTunnel': return 'BoatTunnel'
    if t == 'WarpCommunityCenter': return 'CommunityCenter'
    if t == 'Warp_Sunroom_Door': return 'Sunroom'
    if t not in ('WarpMensLocker', 'LockedDoorWarp', 'Warp', 'WarpWomensLocker') and 'Warp' not in t:
        return None
    if name == 'Mountain' and x == 8 and y == 20:
        return None
    return a[3] if len(a) > 3 else None


IGNORE = {'Backwoods', 'Cellar', 'Farm'}            # WarpPathfindingCache.IgnoreLocationNames
OVERRIDE = {'BoatTunnel': 'IslandSouth'}            # OverrideTargetNames
GENDER = {'BathHouse_MensLocker': 0, 'BathHouse_WomensLocker': 1}


def routes(navs, locs, exclude):
    """WarpPathfindingCache.PopulateCache: per start location every route, in DFS order. Locations the game has
    but this port has no map for are leaves: they have no warps here."""
    by = {n['name']: n for n in navs}
    out = {}

    def explore(name, route, gender):
        if name not in locs or exclude.get(name) or name in route:
            return
        if name in GENDER:
            if gender is not None and gender != GENDER[name]:
                return
            gender = GENDER[name]
        route.append(name)
        if len(route) > 1:
            out.setdefault(route[0], []).append((list(route), gender))
        n = by.get(name)
        if n and (n['warps'] or n['doorT']):
            seen = {name}
            if len(route) > 1: seen.add(route[-2])
            for t in [wp[4] for wp in n['warps']] + n['doorT']:
                t = OVERRIDE.get(t, t)
                if t in seen: continue
                seen.add(t)
                if t in IGNORE or t.startswith('UndergroundMine') or t.startswith('VolcanoDungeon'): continue
                explore(t, route, gender)
        route.pop()

    for n in navs:
        if n['name'] not in IGNORE:
            explore(n['name'], [], None)
    return out


def pack_nav(stg, db):
    """NAV1 body: u16 nloc, then per location {str name, u16 w, u16 h, u8 exclude,
       u16 nwarps {i16 x, i16 y, str target, i16 tx, i16 ty, u8 npc_only},
       u16 ndoors {i16 x, i16 y, str action}, u16 flags[w*h] (RLE: u16 nruns + {u16 count, u16 value})},
       then u16 nnames + str each (every location name a route mentions; route entries index it),
       then per location (same order) u16 nroutes {u8 genders (bit 0 Male, 1 Female, 2 Undefined), u8 len, u16 name[len]}:
       for each end location the first route GetLocationRoute returns for Male, Female and Undefined
       (deduplicated: one entry serves every gender it answers)."""
    maps = Path(stg) / 'maps'
    textures = [Path(stg) / 'maptex', Path(stg) / 'textures']
    locs = nav_locations(db, maps)
    every = {}
    for name, d in db.data('Data/Locations').items():
        if d.get('CreateOnLoad'): every[name] = bool(d.get('ExcludeFromNpcPathfinding'))
    navs = []
    for name, f, ex in locs:
        n = load_nav(name, f, textures)
        n['exclude'] = ex
        if name == 'Mountain': n['doors'].append((16, 7, 'LockedDoorWarp 3 8 LeoTreeHouse 600 2300'))   # ApplyTreehouseIfNecessary; only Leo goes there, once it stands
        n['doorT'] = [t for t in (door_target(name, x, y, a) for x, y, a in sorted(n['doors'], key=lambda d: (d[1], d[0]))) if t]
        navs.append(n)
    rt = routes(navs, set(every), every)
    b = Bin('NAV1')
    b.u16(len(navs))
    raw = 0
    for n in navs:
        b.str(n['name']).u16(n['w']).u16(n['h']).bool(n['exclude'])
        b.u16(len(n['warps']))
        for x, y, tx, ty, t, npc in n['warps']:
            b.i16(x).i16(y).str(t).i16(tx).i16(ty).u8(npc)
        b.u16(len(n['doors']))
        for x, y, a in n['doors']:
            b.i16(x).i16(y).str(a)
        runs, fl = [], n['flags']
        for v in fl:
            if runs and runs[-1][1] == v and runs[-1][0] < 0xFFFF: runs[-1][0] += 1
            else: runs.append([1, v])
        assert len(runs) < 0xFFFF
        b.u16(len(runs))
        for c, v in runs: b.u16(c).u16(v)
        raw += len(fl) * 2
    names = sorted({x for lst in rt.values() for r, _ in lst for x in r} | {n['name'] for n in navs})
    ni = {x: i for i, x in enumerate(names)}
    b.strs(names)
    nroutes = 0
    for n in navs:
        ent = []
        lst = rt.get(n['name'], [])
        for end in dict.fromkeys(r[-1] for r, _ in lst):
            picks = {}
            for g in (0, 1, 2):
                for r, og in lst:
                    if r[-1] == end and (og is None or og == g or g == 2):
                        picks[g] = r
                        break
            groups = {}
            for g, r in picks.items():
                groups[tuple(r)] = groups.get(tuple(r), 0) | 1 << g
            for r, gm in groups.items():
                ent.append((gm, r))
        b.u16(len(ent))
        for gm, r in ent:
            b.u8(gm).u8(len(r))
            for x in r: b.u16(ni[x])
        nroutes += len(ent)
    return b.bytes(), raw, nroutes


def sheets(stg, db):
    chars = db.data('Data/Characters')
    art = Path(stg) / 'art/Characters'
    want = {'Fizz'}   # a SimpleNonVillagerNPC of the island cave (perfection.c)
    for name, c in chars.items():
        tex = (c.get('TextureName') or name).replace('\\', '/')
        if '/' in tex: continue
        want.add(tex)
        for a in c.get('Appearance') or []:
            want.add(a['Sprite'].replace('\\', '/').split('/')[-1])
    out = []
    for p in sorted(art.glob('*.png')):
        if any(p.stem == t or p.stem.startswith(t + '_') for t in want):
            out.append(p)
    return out


def mugshots(stg, db):
    """getMugShotSourceRect of every Data/Characters entry, 16 to a row in data order (npc_data index): the Social page."""
    from PIL import Image
    chars = db.data('Data/Characters')
    sheet = Image.new('RGBA', (16 * 16, 24 * ((len(chars) + 15) // 16)))
    for i, (name, c) in enumerate(chars.items()):
        tex = (c.get('TextureName') or name).replace('\\', '/')
        png = Path(stg) / 'art/Characters' / f'{tex}.png'
        if '/' in tex or not png.exists(): continue
        r = c.get('MugShotSourceRect')
        x, y, w, h = (r['x'], r['y'], r['width'], r['height']) if r else (0, 4 if c.get('Age') == 2 else 0, 16, 24)
        im = Image.open(png).convert('RGBA').crop((x, y, x + min(w, 16), y + min(h, 24)))
        sheet.paste(im, (i % 16 * 16, i // 16 * 24))
    return sheet


def pack(stg, out):
    stg, out = Path(stg), Path(out)
    db = Db(stg)
    written = []
    p = out / 'npc.bin'; p.write_bytes(pack_characters(stg, db)); written.append(p)
    from PIL import Image
    sizes = [(f'size:{q.stem}', '%d %d' % Image.open(q).size) for q in sheets(stg, db)]   # npc.c: frames per row off screen
    sizes += [(f'psize:{q.stem}', '%d %d' % Image.open(q).size)                           # dialogue.c: portrait frames
              for q in sorted((stg / 'art/Portraits').glob('*.png'))]
    p = out / 'npctext.bin'; p.write_bytes(pack_texts(stg, sizes)); written.append(p)
    nav, raw, nr = pack_nav(stg, db)
    p = out / 'nav.bin'; p.write_bytes(nav); written.append(p)
    print(f'[pack_npc] nav: {raw} bytes of tile flags unpacked, {nr} routes', file=sys.stderr)
    p = out / 'npcui.stx'   # Cursors_1_6 (470,447)-(512,480): the DialogueBox question mark and its dots
    p.write_bytes(stx_bytes(Image.open(stg / 'art/LooseSprites/Cursors_1_6.png').convert('RGBA').crop((470, 447, 512, 480))))
    written.append(p)
    p = out / 'mugs.stx'; p.write_bytes(stx_bytes(mugshots(stg, db))); written.append(p)
    bg = Image.new('RGBA', (96, 72))   # ProfileMenu's daybg | nightbg (128x192 UI px) at the 0.375 of 1280x720 -> 480x270
    for i, n in enumerate(('daybg', 'nightbg')):
        bg.paste(Image.open(stg / f'art/LooseSprites/{n}.png').convert('RGBA').resize((48, 72), Image.LANCZOS), (i * 48, 0))
    p = out / 'profbg.stx'; p.write_bytes(stx_bytes(bg)); written.append(p)
    for png, name in [(q, f'chr_{q.stem}') for q in sheets(stg, db)] + [(stg / 'art/TileSheets/emotes.png', 'emotes')]:
        im = Image.open(png).convert('RGBA')
        assert im.width <= PAGE and im.height <= PAGE, png
        p = out / f'{name}.stx'
        p.write_bytes(stx_bytes(im))
        written.append(p)
    return written


if __name__ == '__main__':
    root, a = Path(__file__).resolve().parents[2], sys.argv[1:]
    for f in pack(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets'):
        print(f, f.stat().st_size, 'bytes')
