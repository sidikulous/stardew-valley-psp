#!/usr/bin/env python3
"""Data/mail, Data/SecretNotes, Data/TriggerActions -> assets/mail.bin (src/game/progress/mail.c). Frame: ids.py Bin "SML2".

  u16 nletters x { str key; str text; str title (after "[#]", for the collection); u16 nrecipes x { str recipe; str shown name; u8 cooking } }     sorted by key (bytes)
  u16 ntriggers x { str id; u8 trigger (0 DayEnding, 1 DayStarted); str condition; str skip-forever condition; strs actions }

Secret notes are letters called "note:<n>". A letter's recipes are
the ones it can teach: %item craftingRecipe's own, or for a bare %item cookingRecipe every recipe whose source is "f <sender>
<hearts>", in the order LetterViewerMenu picks them (fewest hearts, later data entry first).
usage: pack_mail.py [staging_dir] [assets_dir]"""
import json, re, sys
from pathlib import Path
from ids import Bin

KNOWN = {'quest', 'id', 'cookingrecipe', 'craftingrecipe', 'money', 'conversationtopic', 'itemrecovery'}


def load(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def pack(stg, out):
    data, strings = Path(stg) / 'data/Data', Path(stg) / 'data/Strings'
    mail, notes, trig = load(data / 'mail.json'), load(data / 'SecretNotes.json'), load(data / 'TriggerActions.json')
    cook, craft = load(data / 'CookingRecipes.json'), load(data / 'CraftingRecipes.json')
    objects, big = load(data / 'Objects.json'), load(data / 'BigCraftables.json')

    def text(token):
        m = re.fullmatch(r'\[LocalizedText Strings\\\\?(\w+):(\w+)\]', token)
        return load(strings / f'{m[1]}.json')[m[2]] if m else token

    def shown(name, cooking):
        """CraftingRecipe.DisplayName: field override, else the produced item's name"""
        f = (cook if cooking else craft)[name].split('/')
        override = f[4 if cooking else 5] if len(f) > (4 if cooking else 5) else ''
        if override and override != 'null':
            return text(override)
        made = f[2].split(' ')[0]
        made = re.sub(r'^\(\w+\)', '', made)
        return text((big if not cooking and f[3] == 'true' else objects)[made]['DisplayName'])

    def recipes(key, body):
        for cmd, arg in re.findall(r'%item (\w+)(.*?)%%', body):
            if cmd.lower() not in KNOWN:
                raise ValueError(f'{key}: %item {cmd} is not handled by mail.c')
            arg = arg.strip()
            if cmd.lower() == 'craftingrecipe':
                n = arg.split(' ')[0]
                n = n if n in craft else n.replace('_', ' ')
                return [(n, shown(n, False), 0)]
            if cmd.lower() == 'cookingrecipe':
                if arg:
                    return [(arg, shown(arg, True), 1)]
                who = key.replace('Cooking', '')
                src = [(int(s[2]), -i, n) for i, (n, v) in enumerate(cook.items())
                       if (s := v.split('/')[3].split(' '))[0] == 'f' and s[1] == who]
                return [(n, shown(n, True), 1) for _, _, n in sorted(src)]
        return []

    b = Bin('SML2')
    titles = {k: v.split('[#]')[1] for k, v in mail.items() if '[#]' in v}
    letters = {k: v.split('[#]')[0] for k, v in mail.items()} | {f'note:{k}': v for k, v in notes.items()}
    if any('%action' in v for v in letters.values()):
        raise ValueError('a letter uses %action: mail.c does not run those')
    b.u16(len(letters))
    for k in sorted(letters, key=str.encode):
        r = recipes(k, letters[k])
        b.str(k).str(letters[k]).str(titles.get(k, '???')).u16(len(r))
        for name, disp, cooking in r:
            b.str(name).str(disp).u8(cooking)
    b.u16(len(trig))
    for t in trig:
        acts = [t['Action']] if t.get('Action') else []
        acts += t.get('Actions') or []
        assert t['MarkActionApplied'] and t['Trigger'] in ('DayEnding', 'DayStarted'), t['Id']
        assert all(a.split(' ')[0] in ('AddMail', 'MarkEventSeen') for a in acts), acts
        b.str(t['Id']).u8(t['Trigger'] == 'DayStarted').str(t['Condition']).str(t.get('SkipPermanentlyCondition') or '').strs(acts)
    p = Path(out) / 'mail.bin'
    p.write_bytes(b.bytes())
    return [p]


if __name__ == '__main__':
    root, a = Path(__file__).resolve().parents[2], sys.argv[1:]
    for f in pack(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets'):
        print(f, f.stat().st_size, 'bytes')
