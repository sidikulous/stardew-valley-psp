#!/usr/bin/env python3
"""Data/Shops (StardewValley.GameData.Shops) packed whole -> shops.bin, read by src/game/items/data_shops.c.

shops.bin "SSH1" (ids.py Bin frame: str = u32 pool offset, 0xFFFFFFFF null; lists u16 count, 0xFFFF = null):
  u16 nshops, then per shop in data order:
    str  id                  Data/Shops key ("SeedShop", "Traveler", ...)
    i32  Currency            0 money, 1 star tokens, 2 Qi coins, 4 Qi gems
    u8   StackSizeVisibility 0 Hide, 1 Show, 2 ShowIfMultiple, 3 null
    str  OpenSound, PurchaseSound, PurchaseRepeatSound
    u8   ApplyProfitMargins  bool?: 0 false, 1 true, 2 null
    qmods PriceModifiers + u8 PriceModifierMode      (ids.Bin.qmods; QMOD_* / QMODE_*)
    u16  nOwners + per owner:
         str Id (defaults to Name), str Name (the ShopOwnerType names are normalised: "AnyOrNone", "Any",
         "None"), u8 Type (0 NamedNpc, 1 Any, 2 AnyOrNone, 3 None), str Condition, str Portrait (raw: null = use
         the NPC, "" = no portrait), u16 nDialogues + {str Id, str Condition, str Dialogue, strs RandomDialogue},
         u8 RandomizeDialogueOnOpen, str ClosedMessage
         (Dialogue / RandomDialogue / ClosedMessage: English, static [LocalizedText]/[EscapedText] tokens resolved
         at pack time; runtime tokens stay literal)
    u16  nVisualTheme + per theme: str Condition, then 9 x {str texture, u8 has_rect, i16 x, y, w, h} for
         WindowBorder, PortraitBackground, DialogueBackground, ItemRowBackground, ItemIconBackground, ScrollUp,
         ScrollDown, ScrollBarFront, ScrollBarBack, then 4 x str color: DialogueColor, DialogueShadowColor,
         ItemRowBackgroundHoverColor, ItemRowTextColor
    strs SalableItemTags     strmap CustomFields
    u16  nItems + per item (ShopItemData, data order):
         spawn (ids.Bin.spawn: GenericSpawnItemDataWithCondition, Condition included)
         item_ref TradeItemId (str + u8 kind + u16 id), i32 TradeItemAmount, i32 Price (-1 = default),
         u8 ApplyProfitMargins (bool?), i32 AvailableStock (-1 unlimited), u8 AvailableStockLimit (0 Global,
         1 Player, 2 None), u8 AvoidRepeat, u8 UseObjectDataPrice, u8 IgnoreShopPriceModifiers,
         qmods PriceModifiers + u8 mode, qmods AvailableStockModifiers + u8 mode,
         strs ActionsOnPurchase, strmap CustomFields

usage: pack_shops.py staging_dir out_dir
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Bin, Db   # noqa: E402

OWNER_TYPES = ['NamedNpc', 'Any', 'AnyOrNone', 'None']
THEME_RECTS = ['WindowBorder', 'PortraitBackground', 'DialogueBackground', 'ItemRowBackground', 'ItemIconBackground',
               'ScrollUp', 'ScrollDown', 'ScrollBarFront', 'ScrollBarBack']
THEME_COLORS = ['DialogueColor', 'DialogueShadowColor', 'ItemRowBackgroundHoverColor', 'ItemRowTextColor']


def owner_type(name):
    """ShopOwnerData.Name setter: Enum.TryParse(ignoreCase) on ShopOwnerType, else a named NPC"""
    for i, t in enumerate(OWNER_TYPES):
        if name is not None and name.lower() == t.lower() and i:   # "NamedNpc" parses too: Type NamedNpc
            return i, t
    if name is not None and name.lower() == 'namednpc':
        return 0, 'NamedNpc'
    return 0, name


def pack_shops(db, out_dir):
    shops = db.data('Data/Shops')
    b = Bin('SSH1')
    b.u16(len(shops))
    nitems = 0
    for sid, s in shops.items():
        b.str(sid).i32(s['Currency'])
        sv = s.get('StackSizeVisibility')
        b.u8(3 if sv is None else sv)
        b.str(s.get('OpenSound')).str(s.get('PurchaseSound')).str(s.get('PurchaseRepeatSound'))
        b.opt_bool(s.get('ApplyProfitMargins'))
        b.qmods(s.get('PriceModifiers')).u8(s['PriceModifierMode'])
        owners = s.get('Owners')
        b.u16(0xFFFF if owners is None else len(owners))
        for o in owners or []:
            t, name = owner_type(o['Name'])
            b.str(o['Id'] if o.get('Id') is not None else name).str(name).u8(t)
            b.str(o.get('Condition')).str(o.get('Portrait'))
            dl = o.get('Dialogues')
            b.u16(0xFFFF if dl is None else len(dl))
            for d in dl or []:
                rd = d.get('RandomDialogue')
                b.str(d['Id']).str(d.get('Condition')).str(db.text(d.get('Dialogue')))
                b.strs(None if rd is None else [db.text(x) for x in rd])
            b.bool(o['RandomizeDialogueOnOpen']).str(db.text(o.get('ClosedMessage')))
        th = s.get('VisualTheme')
        b.u16(0xFFFF if th is None else len(th))
        for t in th or []:
            b.str(t.get('Condition'))
            for k in THEME_RECTS:
                r = t.get(k + 'SourceRect')
                b.str(t.get(k + 'Texture')).bool(r is not None)
                for f in ('x', 'y', 'width', 'height'):
                    b.i16(r[f] if r else 0)
            for k in THEME_COLORS:
                b.str(t.get(k))
        b.strs(s.get('SalableItemTags')).strmap(s.get('CustomFields'))
        items = s.get('Items') or []
        b.u16(len(items))
        for it in items:
            nitems += 1
            b.spawn(it, db)
            b.item_ref(it.get('TradeItemId'), db).i32(it['TradeItemAmount']).i32(it['Price'])
            b.opt_bool(it.get('ApplyProfitMargins')).i32(it['AvailableStock']).u8(it['AvailableStockLimit'])
            b.bool(it['AvoidRepeat']).bool(it['UseObjectDataPrice']).bool(it['IgnoreShopPriceModifiers'])
            b.qmods(it.get('PriceModifiers')).u8(it['PriceModifierMode'])
            b.qmods(it.get('AvailableStockModifiers')).u8(it['AvailableStockModifierMode'])
            b.strs(it.get('ActionsOnPurchase')).strmap(it.get('CustomFields'))
    data = b.bytes()
    with open(os.path.join(out_dir, 'shops.bin'), 'wb') as f:
        f.write(data)
    print(f'pack_shops: {len(shops)} shops, {nitems} items, shops.bin {len(data)} B')
    return [Path(out_dir) / 'shops.bin']


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    pack_shops(Db(sys.argv[1]), sys.argv[2])
