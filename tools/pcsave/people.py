"""What the farmer has done and whom they know: progress marks, statistics, friendships, topics, quests, special orders and the
Community Center's bundles (src/game/core/prog.c, state.c, src/game/people/friends.c, src/game/progress/*.c)."""
import re, struct
from items import IDS, KIND, NIL, OBJECT, SHIRT, T, TYPE, child, children, clamp, flag, number, object_id, pack, pairs, real, text, whole
from farm import days, fixed, number_of, s8, s16, s32, short

ST, WHITE = T['stat_no'], 0xFFFFFFFF
EMOTES = ('happy', 'sad', 'heart', 'exclamation', 'note', 'sleep', 'game', 'question', 'x', 'pause', 'blush', 'angry', 'yes', 'no', 'sick', 'laugh',
          'surprised', 'hi', 'taunt', 'uh', 'music', 'jar')


def cs_hash(s):
    """xxHash32 with the seed 0 (csrand.c)"""
    P1, P2, P3, P4, P5 = 2654435761, 2246822519, 3266489917, 668265263, 374761393
    b = s if isinstance(s, bytes) else s.encode()
    n, at = len(b), 0
    if n >= 16:
        v = [P1 + P2 & WHITE, P2, 0, -P1 & WHITE]
        while at + 16 <= n:
            for i, w in enumerate(struct.unpack_from('<4I', b, at)):
                x = v[i] + w * P2 & WHITE
                v[i] = (x << 13 | x >> 19) * P1 & WHITE
            at += 16
        h = sum((v[i] << r | v[i] >> 32 - r) & WHITE for i, r in enumerate((1, 7, 12, 18)))
    else: h = P5
    h = h + n & WHITE
    while at + 4 <= n:
        x = h + struct.unpack_from('<I', b, at)[0] * P3 & WHITE
        h = ((x << 17 | x >> 15) & WHITE) * P4 & WHITE
        at += 4
    for c in b[at:]:
        x = h + c * P5 & WHITE
        h = ((x << 11 | x >> 21) & WHITE) * P1 & WHITE
    h = (h ^ h >> 15) * P2 & WHITE
    h = (h ^ h >> 13) * P3 & WHITE
    return h ^ h >> 16


class Random:
    """System.Random with a seed (csrand.c)"""
    MAX = 2147483647

    def __init__(self, seed):
        a, mj, mk, ii = [0] * 56, 161803398 - (self.MAX if seed == -2147483648 else abs(seed)), 1, 0
        a[55] = mj
        for _ in range(1, 55):
            ii = (ii + 21) % 55
            a[ii] = mk
            mk = mj - mk
            if mk < 0: mk += self.MAX
            mj = a[ii]
        for _ in range(4):
            for i in range(1, 56):
                v = (a[i] - a[1 + (i + 30) % 55] + 2147483648 & WHITE) - 2147483648
                a[i] = v + self.MAX if v < 0 else v
        self.a, self.i, self.j = a, 0, 21

    def next(self):
        self.i, self.j = self.i % 55 + 1, self.j % 55 + 1
        v = self.a[self.i] - self.a[self.j]
        if v == self.MAX: v -= 1
        if v < 0: v += self.MAX
        self.a[self.i] = v
        return v

    def range(self, lo, hi): return int(self.next() * (1.0 / self.MAX) * (hi - lo)) + lo


# ---- statistics ----
KEPT = {'timesfished', 'precisefishcaught', 'fishingtreasures', 'timesenchanted', 'beachfarmspawns', 'daysplayed', 'fishcaught', 'goodfriends', 'goldentagsturnedin', 'timestossedbaby',
        'chickeneggslayed', 'duckeggslayed', 'rabbitwoolproduced', 'cowmilkproduced', 'goatmilkproduced', 'sheepwoolproduced', 'trufflesfound', 'walnutsfound'}


def statistics(root, p):
    """lower-case name -> number; '' holds the names as they were written"""
    e = child(p, 'stats')
    out, names = {}, {}
    for k, v in pairs(e, 'Values') if e is not None else []:
        n, low = number_of(v), k.lower()
        names.setdefault(low, k)
        out[low] = out.get(low) or n if low == 'averagebedtime' else out.get(low, 0) + max(n, 0)
    if e is not None and number(root, 'lastAppliedSaveFix', 98) < 92:         # SaveMigrator_1_6: the old fields are added
        for c in e:
            if len(c) or not (c.text or '').strip() or c.get(NIL) == 'true': continue
            n, low = max(number_of(c), 0), c.tag.lower()
            names.setdefault(low, c.tag)
            if low != 'averagebedtime' or not out.get(low): out[low] = out.get(low, 0) + n
    out[''] = names
    return out


MARKS = 4096                                                                  # prog.c FLAGS_MAX; the game itself has about 1500


class Flags(set):
    """every mark the game keeps by its name; cs_hash makes the number that is saved"""
    def __init__(self, root, p, where, stats, extra):
        super().__init__(extra)
        many = lambda e, tag, prefix='': self.update(prefix + x.text for x in children(e, tag) if x.text)
        many(p, 'mailReceived')
        self.update('tmr:' + x.text.replace('%&NL&%', '') for x in children(p, 'mailForTomorrow') if x.text)
        many(p, 'eventsSeen', 'ev:'); many(p, 'dialogueQuestionsAnswered', 'da:'); many(p, 'triggerActionsRun', 'ta:')
        many(p, 'secretNotesSeen', 'note:'); many(p, 'achievements', 'ach:'); many(p, 'locationsVisited', 'visited:')
        many(p, 'specialItems', 'special:'); many(p, 'specialBigCraftables', 'special:big:')
        self.update('cook:' + k for k, _ in pairs(p, 'cookingRecipes')); self.update('craft:' + k for k, _ in pairs(p, 'craftingRecipes'))
        many(root, 'collectedNutTracker', 'nut:'); many(root, 'foundBuriedNuts', 'nut:Buried_'); many(root, 'worldStateIDs', 'ws:')
        self.update('taste:%s:%d' % (who, object_id(k)) for who, gifts in pairs(p, 'giftedItems') for k, v in rows(gifts) if number_of(v) == 0 and object_id(k))
        on = lambda cond, *names: self.update(names) if cond else None
        on(flag(root, 'shouldSpawnMonsters'), 'ws:spawnMonstersAtNight')
        on(flag(root, 'skullShrineActivated'), 'ws:skullShrine')
        on(flag(root, 'toggleSkullShrineOvernight'), 'ws:skullShrineToggle')
        on(flag(root, 'goldenCoconutCracked'), 'GoldenCoconutCracked')
        on(flag(root, 'activatedGoldenParrot'), 'ActivatedGoldenParrot')
        on(flag(root, 'farmPerfect'), 'farmPerfect', 'Farm_Eternal')
        for name, old in (('HasRustyKey', 'hasRustyKey'), ('HasSkullKey', 'hasSkullKey'), ('HasClubCard', 'hasClubCard'), ('HasDarkTalisman', 'hasDarkTalisman'), ('HasMagicInk', 'hasMagicInk'),
                          ('HasMagnifyingGlass', 'hasMagnifyingGlass'), ('HasSpecialCharm', 'hasSpecialCharm'), ('HasTownKey', 'HasTownKey'), ('HasUnlockedSkullDoor', 'hasUnlockedSkullDoor'),
                          ('HasDwarvishTranslationGuide', 'canUnderstandDwarves')): on(flag(p, old), name)
        cave = number(p, 'caveChoice')
        on(cave == 1, 'caveBats'); on(cave == 2, 'caveMushrooms')
        on(not flag(p, 'showChestColorPicker', True), 'chestColorsHidden')
        at = lambda name: where.get(name) if where.get(name) is not None else EMPTY
        score = number(at('Farm'), 'grandpaScore')
        on(1 <= score <= 4, 'grandpaScore:%d' % score)
        on(flag(at('Farm'), 'hasSeenGrandpaNote'), 'hasSeenGrandpaNote')
        on(flag(at('Beach'), 'bridgeFixed'), 'ws:beachBridgeFixed'); on(flag(at('Forest'), 'stumpFixed'), 'ws:forestStumpFixed')
        on(flag(at('Woods'), 'hasUnlockedStatue'), 'ws:woodsStatue'); on(flag(at('Railroad'), 'witchStatueGone'), 'witchStatueGone')
        on(flag(at('IslandNorth'), 'caveOpened'), 'islandNorthCaveOpened')
        east, south = at('IslandEast'), at('IslandSouth')
        on(flag(east, 'bananaShrineComplete'), 'island:bananaShrine')
        on(flag(east, 'bananaShrineComplete') and not flag(east, 'bananaShrineNutAwarded'), 'island:bananaOwed')
        on(flag(south, 'resortRestored') and not flag(south, 'resortOpenToday', True), 'resortClosed'); on(flag(south, 'shouldToggleResort'), 'resortToggle')
        on(any(flag(c, 'giftboxIsStarterGift') for _, c in pairs(at('FarmHouse'), 'objects')), 'starterGift')
        for low, k in stats[''].items():
            if stats.get(low) and low not in T['stat'] and low not in KEPT and not low.startswith('squidfestscore_'): self.add(k)
        self.numbers = [0] * 64
        for low, i in T['stat'].items(): self.numbers[i] = stats.get(low, 0)
        for k, e, name in (('LOST_BOOKS', root, 'lostBooksFound'), ('WALNUTS', root, 'goldenWalnuts'), ('WALNUTS_FOUND', root, 'goldenWalnutsFound'), ('MINI_BINS', root, 'miniShippingBinsObtained'),
                           ('TREASURE_TOTEMS', root, 'treasureTotemsUsed'), ('MONEY_EARNED', p, 'totalMoneyEarned'), ('MINE_LEVEL', p, 'deepestMineLevel'), ('CLUB_COINS', p, 'clubCoins'),
                           ('QI_GEMS', p, 'qiGems'), ('TRASH_CAN', p, 'trashCanLevel')): self.numbers[ST[k]] = number(e, name)
        self.numbers[ST['STAR_TOKENS']] = 0

    def has(self, name): return name in self

    def chunk(self, lost):
        got = sorted({cs_hash(k) for k in self})
        if len(got) > MARKS: lost('%d marks of what was done and read' % (len(got) - MARKS))
        got = got[:MARKS]
        return struct.pack('<H%dI' % len(got), len(got), *got) + bytes([64]) + struct.pack('<64I', *(clamp(n, 0, WHITE) for n in self.numbers))


class _Empty:
    tag, text = '', None
    def find(self, _): return None
    def get(self, _, d=None): return d


EMPTY = _Empty()


def rows(v):
    """the pairs of a dictionary that is itself a value"""
    out = []
    for i in v.findall('item'):
        k, x = i.find('key'), i.find('value')
        key = (k[0].text if len(k) else k.text) if k is not None else None
        if key and x is not None: out.append((key, x[0] if len(x) else x))
    return out


def topics(p, lost):
    now = [(k, number_of(v)) for k, v in pairs(p, 'activeDialogueEvents') if len(k.encode()) < 56][:200]
    past = [(k, clamp(number_of(v), 0, 105)) for k, v in pairs(p, 'previousActiveDialogueEvents') if '_memory_' not in k and len(k.encode()) < 40]
    past = sorted(past, key=lambda t: t[1])[:640]
    return struct.pack('<BH', len(now), len(past)) + b''.join(fixed(k, 56) + struct.pack('<h', s16(n)) for k, n in now) + b''.join(fixed(k, 40) + bytes([n]) for k, n in past)


def notes(p):
    """the letters in the order they came, for the collection"""
    known = set(T['letters'])
    got = [k for k in dict.fromkeys(x.text for x in children(p, 'mailReceived')) if k in known][-512:]
    yield struct.pack('<H%dI' % len(got), len(got), *(cs_hash(k) for k in got))


# ---- friends ----
STATUS = {'Friendly': 0, 'Dating': 1, 'Engaged': 2, 'Married': 3, 'Divorced': 5}


def friends(p, me, today, lost, kids):
    """(the marriage, the spouse's name, the chunk)"""
    marriage, out, spouse = {'roommate': 0, 'birth': -1}, [], text(p, 'spouse')
    if spouse and spouse not in T['villagers']:
        lost('the marriage to another player')
        spouse = ''
    for name, f in pairs(p, 'friendshipData'):
        if name not in T['villagers'] and name not in kids or len(out) >= 64:
            lost('the friendship with ' + name)
            continue
        status, room, wedding = STATUS.get(text(f, 'Status'), 0), flag(f, 'RoommateMarriage'), days(f, 'WeddingDate')
        if room and status == 3: status = 4
        if name == spouse: marriage = {'roommate': room, 'birth': days(f, 'NextBirthingDate')}
        out.append(fixed(name, 24) + struct.pack('<iBBBBBiii', s32(number(f, 'Points')), status, flag(f, 'TalkedToToday'), flag(f, 'ProposalRejected'), clamp(number(f, 'GiftsToday'), 0, 255),
                                                 clamp(number(f, 'GiftsThisWeek'), 0, 255), days(f, 'LastGiftDate'), max(today - wedding, 0) if wedding > 0 and status in (3, 4) else 0, wedding))
    gifts = []
    for name, g in pairs(p, 'giftedItems'):
        if name in T['villagers']: gifts += [fixed(name, 24) + struct.pack('<HH', object_id(k), clamp(number_of(v), 0, 65535)) for k, v in rows(g) if object_id(k) and number_of(v) > 0]
    gifts = gifts[:65535]
    return marriage, spouse, bytes([len(out)]) + b''.join(out) + fixed(spouse, 24) + struct.pack('<H', len(gifts)) + b''.join(gifts)


# ---- quests ----
BASIC, CRAFTING, DELIVERY, MONSTER, SOCIAL, LOCATION, FISHING, BUILDING, HARVEST, RESOURCE, LOST, SECRET = 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 20, 21
QUESTS = {None: BASIC, 'CraftingQuest': CRAFTING, 'ItemDeliveryQuest': DELIVERY, 'SlayMonsterQuest': MONSTER, 'SocializeQuest': SOCIAL, 'GoSomewhereQuest': LOCATION, 'FishingQuest': FISHING,
          'HaveBuildingQuest': BUILDING, 'ItemHarvestQuest': HARVEST, 'ResourceCollectionQuest': RESOURCE, 'LostItemQuest': LOST, 'SecretLostItemQuest': SECRET}
ITEM = {DELIVERY: 'item', FISHING: 'whichFish', RESOURCE: 'resource', HARVEST: 'itemIndex', LOST: 'itemIndex', SECRET: 'itemIndex', CRAFTING: 'indexToCraft'}
NEED = {DELIVERY: 'number', HARVEST: 'number', RESOURCE: 'number', FISHING: 'numberToFish', MONSTER: 'numberToKill'}
HAVE = {RESOURCE: 'numberCollected', FISHING: 'numberFished', MONSTER: 'numberKilled'}
WHO = {DELIVERY: 'target', RESOURCE: 'target', FISHING: 'target', MONSTER: 'target', LOST: 'npcName', SECRET: 'npcName'}


def words(e):
    """a DescriptionElement -> the marks quest_daily.c reads, so that the text follows the language of the PSP"""
    key = text(e, 'xmlKey').replace('\\', '/')
    if not key.strip(): return ''
    key = re.sub(r'^Strings/StringsFromCSFiles:', '', key).removeprefix('Strings/')
    subs = []
    for a in children(e, 'param'):
        typ = a.get(TYPE) or ''
        if typ == 'DescriptionElement' or a.find('xmlKey') is not None: subs.append(words(a))
        elif a.find('itemId') is not None and not flag(a, 'bigCraftable'): subs.append('\4%d\3' % object_id(text(a, 'itemId')))
        elif a.find('objectsToDrop') is not None: subs.append('\6%s\3' % text(a, 'name'))
        elif a.find('name') is not None: subs.append('\5%s\3' % text(a, 'name'))
        else: subs.append(a.text or '')
    look = not subs and ('Dialogue.cs.7' in key or 'Dialogue.cs.8' in key)
    return ('\7' if look else '\1') + key + ''.join('\2' + s for s in subs) + '\3'


def quest(q, lost):
    kind = QUESTS.get(q.get(TYPE))
    if kind is None: return lost(text(q, 'questTitle') or q.get(TYPE), 'the journal')
    if kind == BASIC and number(q, 'questType') == 8: kind = BUILDING                                 # SaveMigrator_1_6, fix 95
    id = text(q, 'id')
    if id and id not in T['quests']: return lost(text(q, 'questTitle') or 'a quest', 'the journal')
    f = (flag(q, 'accepted') | flag(q, 'completed') << 1 | flag(q, 'dailyQuest') << 2 | flag(q, 'showNew') << 3 | flag(q, 'canBeCancelled') << 4 | flag(q, 'destroy') << 5 | flag(q, 'itemFound') << 6)
    ikind, iid, icat, need, have = 0, 0, 0, max(number(q, NEED.get(kind, ''), 1), 1), number(q, HAVE.get(kind, '')) if kind in HAVE else 0
    sid = text(q, ITEM[kind]) if kind in ITEM else ''
    if sid.lstrip('-').isdigit() and whole(sid) < 0: icat = whole(sid)
    elif sid:
        t, _, bare = sid[1:].partition(')') if sid.startswith('(') else ('BC' if flag(q, 'isBigCraftable') else 'O', '', sid)
        if t not in KIND or bare not in IDS[t]: return lost(text(q, 'questTitle') or 'a quest', 'the journal')
        ikind, iid = KIND[t], IDS[t][bare]
    lo = total = 0
    if kind == SOCIAL:
        for w in children(q, 'whoToGreet'):
            if w.text in T['villagers']: lo |= 1 << T['villagers'].index(w.text)
        total = clamp(number(q, 'total'), 0, 255)
    desc = msg = ''
    if not id or flag(q, 'dailyQuest'):
        desc = ''.join(words(e) for e in children(q, 'parts')) or text(q, '_questDescription')
        msg = ''.join(words(e) for e in children(q, 'dialogueparts')) or text(q, 'targetMessage')
        if len(desc.encode()) >= 640: desc = text(q, '_questDescription')
        if len(msg.encode()) >= 640: msg = text(q, 'targetMessage')
    long = lambda s: (lambda b: struct.pack('<H', len(b)) + b)(s.encode()[:639].decode('utf-8', 'ignore').encode())
    monster = text(q, 'monsterName') if kind == MONSTER else ''
    return (short(id, 8) + struct.pack('<BBbiIIBHhhh', kind, f, s8(number(q, 'daysLeft')), s32(max(number(q, 'dayQuestAccepted', -1) + 1, 0) or -1), clamp(number(q, 'moneyReward'), 0, WHITE), clamp(number(q, 'reward'), 0, WHITE),
                                       ikind, iid, s16(icat), s16(need), s16(have)) + short(text(q, WHO[kind]) if kind in WHO else '', 16) + short(monster, 20) +
            struct.pack('<QB', lo, total) + long(desc) + long(msg))


def quests(root, p, lost):
    got = [r for r in (quest(q, lost) for q in children(p, 'questLog') if not flag(q, 'destroy')) if r]
    for _ in got[40:]: lost('a quest too many', 'the journal')
    got = got[:40]
    return bytes([len(got)]) + b''.join(got) + b'\0'                          # the board's note is not in a PC save either: the morning makes it


# ---- special orders ----
OBJECTIVES = {'CollectObjective': 0, 'DeliverObjective': 1, 'DonateObjective': 2, 'FishObjective': 3, 'GiftObjective': 4, 'JKScoreObjective': 5, 'ReachMineFloorObjective': 6,
              'ShipObjective': 7, 'SlayObjective': 8}
DURATION = ('Week', 'Month', 'TwoWeeks', 'TwoDays', 'ThreeDays', 'OneDay')


def order(o, world, lost, me):
    key = text(o, 'questKey')
    known = T['orders'].get(key)
    goals = [g for g in children(o, 'objectives') if g.get(TYPE) in OBJECTIVES]
    if not known or len(goals) != len(known['objectives']) or len(goals) > 6: return lost('a special order (%s)' % (text(o, 'requester') or key), 'the board')
    chosen, picked = [-1, -1], ['', '']
    for k, v in pairs(o, 'selectedRandomElements'):
        if k in known['elements'][:2]: chosen[known['elements'].index(k)] = clamp(number_of(v), -1, 127)
    for k, v in pairs(o, 'preSelectedItems'):
        if k in known['elements'][:2]: picked[known['elements'].index(k)] = v.text or ''
    mine = lambda name: any(k == me and v.text == 'true' for k, v in pairs(o, name))
    f = flag(o, 'appliedSpecialRules') | mine('participantsIDs') << 1 | mine('unclaimedRewardsIDs') << 2 | mine('seenParticipantsIDs') << 3 | flag(o, 'readyForRemoval') << 4
    money = next((int(number(r, 'amount') * real(r, 'multiplier', 1.0)) for r in children(o, 'rewards') if r.get(TYPE) == 'MoneyReward'), 0)
    state = {'InProgress': 0, 'Complete': 1, 'Failed': 2}.get(text(o, 'questState'), 0)
    length = text(o, 'duration') or text(o, 'questDuration')
    given = world.items(children(o, 'donatedItems'), 'a special order', 36)
    return (short(key, 32) + struct.pack('<I', number(o, 'generationSeed') & WHITE) + b''.join(struct.pack('<b', c) + short(t, 24) for c, t in zip(chosen, picked)) +
            struct.pack('<BBIIBB', state, DURATION.index(length) if length in DURATION else 0, clamp(number(o, 'dueDate'), 0, WHITE), clamp(money, 0, WHITE), f, len(goals)) +
            b''.join(struct.pack('<BIIB', OBJECTIVES[g.get(TYPE)], clamp(number(g, 'currentCount'), 0, WHITE), clamp(number(g, 'maxCount'), 0, WHITE), flag(g, 'confirmed')) for g in goals) +
            bytes([len(given)]) + b''.join(pack(i) for i in given))


def orders(root, stats, world, lost, me):
    out = []
    for name, most in (('specialOrders', 8), ('availableSpecialOrders', 6)):
        got = [r for r in (order(o, world, lost, me) for o in children(root, name)) if r][:most]
        out += [bytes([len(got)]), *got]
    for name, most in (('completedSpecialOrders', 64), ('acceptedSpecialOrderTypes', 8)):
        got = list(dict.fromkeys(x.text or '' for x in children(root, name)))[:most]
        out += [bytes([len(got)]), *(short(k, 24) for k in got)]
    return b''.join(out) + struct.pack('<Hh', clamp(stats.get('specialorderprizetickets', 0), 0, 65535), s16(number(root, 'mine_lowestLevelReachedForOrder', -1)))


# ---- bundles ----
def remixed(seed, legacy):
    """BundleGenerator.Generate for a farm's number: 'Area/key' -> the ingredients"""
    n = seed * 9.0
    red = lambda v: int(v) if v < 2147483647.0 else int(v % 2147483647.0)
    r = Random(red(n % 2147483647.0) if legacy else (cs_hash(struct.pack('<5i', red(n), 0, 0, 0, 0)) + 2147483648 & WHITE) - 2147483648)
    out = {}
    for area in T['random_bundles']:
        keys, sets, left, chosen = area['keys'], area['sets'], list(area['bundles']), {}
        if sets:
            for b in sets[r.range(0, len(sets))]: chosen[b['index']] = b
        for j in range(len(keys)):
            if j in chosen: continue
            fit = [b for b in left if b['index'] == j] or [b for b in left if b['index'] == -1]
            if not fit: continue
            b = fit[r.range(0, len(fit))]
            left.remove(b)
            chosen[j] = b
        for k, b in chosen.items():
            if k < len(keys): out['%s/%d' % (area['area'], keys[k])] = ingredients(r, b)
    return out


def ingredients(r, b):
    s = b['items']
    while '[' in s:
        at = s.rindex('[')
        end = s.find(']', at)
        if end < 0: break
        parts = s[at + 1:end].split('|')
        s = s[:at] + parts[r.range(0, len(parts))] + s[end + 1:]
    got = [e for e in s.split(',') if len(e.split()) == 3]
    while len(got) > (b['pick'] if b['pick'] >= 0 else len(got)): del got[r.range(0, len(got))]
    return ' '.join(' '.join(e.split()) for e in got)


def bundles(root, center, lost):
    """the Community Center: what the PC save asks for has to be what the port works out for this farm, otherwise only finished bundles count"""
    number_key = lambda k: whole(k.rsplit('/', 1)[-1], -1)
    asked = {k: v.text or '' for k, v in pairs(root, 'bundleData')}
    plain = T['bundles']
    want = {k: ' '.join(v.split('/')[2].split()) for k, v in asked.items() if v.count('/') >= 2} or plain
    same = lambda have: all(want.get(k, v) == v for k, v in have.items())
    mixed = 0
    here = plain
    if not same(plain):
        here = plain | remixed(number(root, 'uniqueIDForThisGame') & WHITE, flag(root, 'useLegacyRandom'))
        mixed = 1
    done = {whole(k, -1): [x.text == 'true' for x in (v[0] if len(v) and len(v[0]) else v)] for k, v in pairs(center, 'bundles')} if center is not None else {}
    prize = {whole(k, -1): v.text == 'true' for k, v in pairs(center, 'bundleRewards')} if center is not None else {}
    needed = {number_key(k): v.split('/') for k, v in asked.items()}
    out = [bytes([mixed, len(here)])]
    for k, items in here.items():
        n, tokens = number_key(k), len(items.split())
        marks = done.get(n, [])
        if want.get(k, items) != items:
            f = needed.get(n, [])
            slots = whole(f[4]) if len(f) > 4 and f[4].isdigit() else len(f[2].split()) // 3 if len(f) > 2 else 1
            if marks and sum(marks[:max(len(f[2].split()) // 3, 1) if len(f) > 2 else None]) >= slots: marks = [True] * tokens
            else:
                if any(marks): lost('the items in the %s bundle' % (f[0] if f else k), 'the Community Center')
                marks = []
        marks = (marks + [False] * tokens)[:tokens]
        out.append(bytes([n, tokens, *marks, prize.get(n, False)]))
    areas = [x.text == 'true' for x in children(center, 'areasComplete')] if center is not None else []
    out.append(bytes([sum(a << i for i, a in enumerate(areas[:6])), any(flag(center, n) for n in ('missedRewardsChestVisible',)) if center is not None else 0]))
    return b''.join(out)


def tailored_item(k):
    """a key of Farmer.tailoredItems: 'C 1223 1', 'H 40 1'; (kind, id) or None"""
    f = k.split()
    if len(f) != 3: return None
    for t in ('S', 'P') if f[0] == 'C' else (f[0],):
        if t in KIND and f[1] in IDS[t]: return KIND[t], IDS[t][f[1]]
    return None
