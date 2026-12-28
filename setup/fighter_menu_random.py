"""Generate the owned APT actions for Battle's Random tile, Y and team previews.

The selectors still submit the real fighter through their normal confirmation
path. The only added selection state belongs to the front-end movie.
"""
from pathlib import Path
import sys

if __name__ == '__main__':
    # The bundled Windows interpreter uses a ._pth file and omits the script directory.
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from fighter_menu import Action
from fighter_random_tile_art import pixels


def build_action(screen, *, initialize_team=False, base=0):
    action = Action(base)
    def var(name):
        return lambda: action.variable(name)

    def integer(value):
        return lambda: action.integer(value)

    def string(value):
        return lambda: action.string(value)

    def at(array, index):
        def emit():
            array()
            index()
            action.op('GetMember')
        return emit

    def member(obj, name):
        return at(obj, string(name))

    def call(name, *args, obj=None):
        def emit():
            for arg in reversed(args):
                arg()
            action.integer(len(args))
            if obj:
                obj()
            action.string(name)
            action.op('CallMethod' if obj else 'CallFunction')
        return emit

    def discard(emit):
        emit()
        action.op('Pop')

    def setmember(obj, index, value):
        obj()
        index()
        value()
        action.op('SetMember')

    def setvar(name, value):
        action.string(name)
        value()
        action.op('SetVariable')

    def equals(lhs, rhs):
        lhs()
        rhs()
        action.op('Equals2')

    def slot():
        action.variable('aSlot')
        action.variable('port')
        action.integer(1)
        action.op('Subtract')
        action.op('GetMember')

    def clip(prefix, suffix=''):
        def emit():
            action.string(prefix)
            action.variable('slot')
            action.op('Add2')
            if suffix:
                action.string(suffix)
                action.op('Add2')
            action.op('GetVariable')
        return emit

    def ret():
        action.op('EA_PushUndefined')
        action.op('Return')

    def undefined():
        action.op('EA_PushUndefined')

    def array():
        action.integer(0)
        action.string('Array')
        action.op('NewObject')

    def this():
        action.op('EA_PushThisVar')

    pick = member(var('grid'), '_recompRandomPick')
    grid = at(var('aThumbGrids'), var('slot'))
    name = clip('szFighterName')
    root = member(var('_level0'), '_root')
    random_slots = member(root, '_recompRandomSlots')

    if screen == 'team':
        # Wait until loadMovie has installed the real clips. Mask those
        # instances before the original callback shows the thumbnails and
        # enables team input. The game can still measure and move the clips.
        setvar('_recompStockThumbsDone', var('ThumbsDoneLoading'))

        def thumbs_done():
            for participant in range(4):
                ordinary = action.unique()
                at(random_slots, integer(participant))()
                action.op('Not')
                action.branch('BranchIfTrue', ordinary)
                for clip_name in ('thumbnail', 'port'):
                    setmember(var(f'{clip_name}{participant}'), string('_alpha'), integer(0))
                action.label(ordinary)
            discard(call('_recompStockThumbsDone', obj=this))
            ret()

        action.function('ThumbsDoneLoading', [], thumbs_done)
        if initialize_team:
            discard(call('Initialize', obj=this))
        return action

    setmember(root, string('_recompRandomSlots'), array)

    # The native first frame has built the roster and the fighter-pack
    # extension has appended its entries. The grids construct on frame two.
    tile = var('_recompRandomTile')
    setvar('_recompRandomTile', lambda: (action.integer(0), action.string('Object'), action.op('NewObject')))
    for method, value in (('getID', var('BAD_INDEX')), ('getThumbID', var('BAD_INDEX')),
                          ('isLocked', lambda: action.op('EA_PushFalse'))):
        def getter(value=value):
            value()
            action.op('Return')
        tile()
        action.string(method)
        action.function('', [], getter)
        action.op('SetMember')
    discard(call('push', tile, obj=var('aCharacters')))

    # Keep the cursor and its roster position untouched. While a pick is ready,
    # the stock confirm/cancel paths read this separate CCharacter reference.
    grid_proto = member(var('CThumbGrid'), 'prototype')
    setmember(grid_proto, string('_recompNormalSelectedChar'), member(grid_proto, 'getSelectedChar'))

    def selected():
        actual = action.unique()
        candidate = member(this, '_recompRandomPick')
        equals(candidate, undefined)
        action.branch('BranchIfTrue', actual)
        candidate()
        action.op('Return')
        action.label(actual)
        call('_recompNormalSelectedChar', obj=this)()
        action.op('Return')

    action.method('CThumbGrid', 'getSelectedChar', [], selected)

    # During confirmation, keep the native outfit path available. On Back,
    # a random slot goes straight to browsing without showing the outfit menu.
    char_proto = member(var('CCharacter'), 'prototype')
    setmember(char_proto, string('_recompStockNumClothes'), member(char_proto, 'numClothes'))

    def num_clothes():
        ordinary = action.unique()
        var('_recompConfirmingRandom')()
        action.branch('BranchIfTrue', ordinary)
        member(this, '_recompRandomReady')()
        action.op('Not')
        action.branch('BranchIfTrue', ordinary)
        action.integer(1)
        action.op('Return')
        action.label(ordinary)
        call('_recompStockNumClothes', obj=this)()
        action.op('Return')

    action.method('CCharacter', 'numClothes', [], num_clothes)

    def show_choice():
        for obj in (clip('portrait'), clip('player', 'Stats')):
            setmember(obj, string('_visible'), var('show'))
        if_random = action.unique()
        var('show')()
        action.op('Not')
        action.branch('BranchIfTrue', if_random)
        discard(call('selectChar', obj=grid))
        ret()
        action.label(if_random)
        for line in range(4):
            # Fighter packs may provide extra fitted name fields alongside the
            # stock one. Clear those labels with the ordinary name still hidden.
            action.string('_recompFighterLabel')
            action.variable('slot')
            action.op('Add2')
            action.string(f'_{line}')
            action.op('Add2')
            action.op('GetVariable')
            action.string('text')
            action.string('')
            action.op('SetMember')
        setmember(name, string('text'), string('Random'))
        setmember(name, string('_visible'), lambda: action.op('EA_PushTrue'))

    action.function('_recompShowOrdinaryChoice', ['slot','show'], show_choice)

    # The stock redraw creates a cell for the tile. Hide that cell's native
    # thumbnail and draw our artwork below its separate cursor highlight.
    for method in ('redraw', 'selectChar', 'deselectChar'):
        setmember(grid_proto, string('_recompRandomBase' + method), member(grid_proto, method))

    def random_highlighted():
        equals(call('getSelectedChar', obj=this), tile)

    # Match the warm, low-contrast tones of the unselected fighter portraits.
    # Apply the transform to the parent so it survives loading the artwork.
    for transform, red, green, blue in (
        ('_recompRandomColorNormal', (42, 48), (41, 47), (53, 24)),
        ('_recompRandomColorSelected', (100, 0), (100, 0), (100, 0)),
    ):
        setvar(transform, lambda: (action.integer(0), action.string('Object'), action.op('NewObject')))
        for channel, (scale, offset) in zip('rgba', (red, green, blue, (100, 0))):
            setmember(var(transform), string(channel + 'a'), integer(scale))
            setmember(var(transform), string(channel + 'b'), integer(offset))

    def art_state():
        color = member(this, '_recompRandomArtColor')
        muted, done = action.unique(), action.unique()
        equals(color, undefined)
        action.branch('BranchIfTrue', done)
        var('highlighted')()
        action.op('Not')
        action.branch('BranchIfTrue', muted)
        discard(call('setTransform', var('_recompRandomColorSelected'), obj=color))
        action.branch('BranchAlways', done)
        action.label(muted)
        discard(call('setTransform', var('_recompRandomColorNormal'), obj=color))
        action.label(done)
        ret()

    action.method('CThumbGrid', '_recompSetRandomArtState', ['highlighted'], art_state)

    def redraw():
        def dimension(name):
            return member(this, name)

        def final_index():
            dimension('iNumChars')()
            action.op('Decrement')

        def row():
            final_index()
            dimension('iWidth')()
            action.op('Divide')
            action.op('ToInteger')
            dimension('iWindowTop')()
            action.op('Subtract')

        def column():
            final_index()
            dimension('iWidth')()
            action.op('Modulo')

        def thumbnails():
            dimension('sTargetClip')()
            action.string('.thumbNails')
            action.op('Add2')
            action.op('GetVariable')

        action.local('thumbs', thumbnails)
        action.local('row', row)
        action.local('art', member(var('thumbs'), '_recompRandomArt'))
        action.local('tileClip', undefined)
        hidden, existing, native, done = [action.unique() for _ in range(4)]
        var('row')()
        action.integer(0)
        action.op('LessThan2')
        action.branch('BranchIfTrue', hidden)
        var('row')()
        dimension('iHeight')()
        action.op('LessThan2')
        action.op('Not')
        action.branch('BranchIfTrue', hidden)

        equals(var('art'), undefined)
        action.op('Not')
        action.branch('BranchIfTrue', existing)
        discard(call('createEmptyMovieClip', string('_recompRandomArt'), var('depth'), obj=var('thumbs')))
        setvar('depth', lambda: (var('depth')(), action.op('Increment')))
        setvar('art', member(var('thumbs'), '_recompRandomArt'))
        def art_color():
            action.variable('art')
            action.integer(1)
            action.string('Color')
            action.op('NewObject')
        setmember(this, string('_recompRandomArtColor'), art_color)
        discard(call('createEmptyMovieClip', string('raster'), integer(1), obj=var('art')))
        discard(call('FuncCall', string('Random.TileArt()'), obj=root))
        action.string('test/test.swf')
        member(var('art'), 'raster')()
        action.op('GetURL2')
        action.label(existing)
        for axis, coordinate, pitch in (('_x', column, 'kThumbXMove'), ('_y', var('row'), 'kThumbYMove')):
            setmember(var('art'), string(axis), lambda: (coordinate(), var(pitch)(), action.op('Multiply')))
        setmember(var('art'), string('_visible'), integer(1))

        def tile_clip():
            # The scrollable rows name the thumbnails thumb1, thumb2, etc.
            action.string('thumb')
            action.variable('row')
            dimension('iWidth')()
            action.op('Multiply')
            column()
            action.op('Add2')
            action.op('Increment')
            action.op('Add2')

        setvar('tileClip', tile_clip)
        action.branch('BranchAlways', native)
        action.label(hidden)
        setmember(var('art'), string('_visible'), integer(0))
        action.label(native)
        discard(call('_recompRandomBaseredraw', obj=this))
        equals(var('tileClip'), undefined)
        action.branch('BranchIfTrue', done)
        setmember(at(var('thumbs'), var('tileClip')), string('_visible'), integer(0))
        discard(call('_recompSetRandomArtState', random_highlighted, obj=this))
        action.label(done)
        ret()

    action.method('CThumbGrid', 'redraw', [], redraw)

    def select():
        ordinary, native = action.unique(), action.unique()
        action.local('slot', member(this, 'iPlayer'))
        action.local('highlighted', random_highlighted)
        discard(call('_recompSetRandomArtState', var('highlighted'), obj=this))
        var('highlighted')()
        action.op('Not')
        action.branch('BranchIfTrue', ordinary)
        setmember(this, string('_recompRandomHover'), integer(1))
        discard(call('_recompShowOrdinaryChoice', var('slot'), integer(0)))
        ret()
        action.label(ordinary)
        member(this, '_recompRandomHover')()
        action.op('Not')
        action.branch('BranchIfTrue', native)
        setmember(this, string('_recompRandomHover'), integer(0))
        for obj in (clip('portrait'), clip('player', 'Stats')):
            setmember(obj, string('_visible'), integer(1))
        action.label(native)
        discard(call('_recompRandomBaseselectChar', obj=this))
        ret()

    action.method('CThumbGrid', 'selectChar', [], select)

    def deselect():
        ordinary = action.unique()
        random_highlighted()
        action.op('Not')
        action.branch('BranchIfTrue', ordinary)
        discard(call('_recompSetRandomArtState', integer(0), obj=this))
        ret()
        action.label(ordinary)
        discard(call('_recompRandomBasedeselectChar', obj=this))
        ret()

    action.method('CThumbGrid', 'deselectChar', [], deselect)

    def random_choice():
        unavailable, loop, next_char, choose = [action.unique() for _ in range(4)]
        action.local('slot', slot)
        action.local('grid', grid)
        equals(var('grid'), undefined)
        action.branch('BranchIfTrue', unavailable)
        equals(at(var('nFocus'), var('slot')), integer(0))
        action.op('Not')
        action.branch('BranchIfTrue', unavailable)

        action.local('eligible', array)
        # Index zero is the created-fighter placeholder in each native selector.
        action.local('index', integer(1))
        action.label(loop)
        var('index')()
        member(var('aCharacters'), 'length')()
        action.op('LessThan2')
        action.op('Not')
        action.branch('BranchIfTrue', choose)
        action.local('candidate', at(var('aCharacters'), var('index')))
        equals(var('candidate'), tile)
        action.branch('BranchIfTrue', next_char)
        equals(member(var('candidate'), 'iTakenBy'), var('BAD_INDEX'))
        action.op('Not')
        action.branch('BranchIfTrue', next_char)
        call('isLocked', obj=var('candidate'))()
        action.branch('BranchIfTrue', next_char)
        discard(call('push', var('candidate'), obj=var('eligible')))
        action.label(next_char)
        setvar('index', lambda: (var('index')(), action.op('Increment')))
        action.branch('BranchAlways', loop)
        action.label(choose)
        length = member(var('eligible'), 'length')
        equals(length, integer(0))
        action.branch('BranchIfTrue', unavailable)
        def roll():
            call('random', obj=var('Math'))()
            length()
            action.op('Multiply')
            action.op('ToInteger')
        action.local('candidate', at(var('eligible'), roll))
        setmember(var('grid'), string('_recompRandomPick'), var('candidate'))
        setmember(var('candidate'), string('_recompRandomReady'), integer(1))
        setmember(random_slots, var('slot'), integer(1))
        discard(call('_recompShowOrdinaryChoice', var('slot'), integer(0)))

        # The stock handler takes the controller port and resolves aSlot again.
        # That lets the same pad advance independently through its CPU slots.
        setvar('_recompConfirmingRandom', integer(1))
        discard(call('keyXHandler', var('port')))
        done = action.unique()
        equals(at(var('nFocus'), var('slot')), integer(1))
        action.op('Not')
        action.branch('BranchIfTrue', done)
        setmember(var('aClothIndex'), var('slot'), call('getFirstUnlockedSet', obj=var('candidate')))
        discard(call('keyXHandler', var('port')))
        action.label(done)
        setvar('_recompConfirmingRandom', integer(0))
        action.label(unavailable)
        ret()

    action.function('keyOption1', ['port'], random_choice)

    setvar('_recompRandomBaseConfirm', var('keyXHandler'))

    def confirm():
        native = action.unique()
        var('_recompConfirmingRandom')()
        action.branch('BranchIfTrue', native)
        action.local('slot', slot)
        equals(at(var('nFocus'), var('slot')), integer(0))
        action.op('Not')
        action.branch('BranchIfTrue', native)
        equals(call('getSelectedChar', obj=grid), tile)
        action.op('Not')
        action.branch('BranchIfTrue', native)
        discard(call('keyOption1', var('port')))
        ret()
        action.label(native)
        discard(call('_recompRandomBaseConfirm', var('port')))
        ret()

    action.function('keyXHandler', ['port'], confirm)

    setvar('_recompStockShowCharTaken', var('showCharTaken'))
    def taken():
        done = action.unique()
        member(var('fighter'), '_recompRandomReady')()
        action.branch('BranchIfTrue', done)
        discard(call('_recompStockShowCharTaken', var('slot'), var('fighter')))
        action.label(done)
        ret()
    action.function('showCharTaken', ['slot', 'fighter'], taken)

    setvar('_recompStockBack', var('keyBackHandler'))
    def back():
        loop, next_grid, done = [action.unique() for _ in range(3)]
        discard(call('_recompStockBack', var('port')))
        # Back can move the primary controller to an earlier slot and then
        # cancel that slot recursively. Inspect the finalized owner state.
        action.local('slot', integer(0))
        action.label(loop)
        var('slot')()
        var('PLAYERS')()
        action.op('LessThan2')
        action.op('Not')
        action.branch('BranchIfTrue', done)
        action.local('grid', grid)
        equals(var('grid'), undefined)
        action.branch('BranchIfTrue', next_grid)
        action.local('candidate', pick)
        equals(var('candidate'), undefined)
        action.branch('BranchIfTrue', next_grid)
        equals(member(var('candidate'), 'iTakenBy'), var('BAD_INDEX'))
        action.op('Not')
        action.branch('BranchIfTrue', next_grid)
        setmember(var('grid'), string('_recompRandomPick'), undefined)
        setmember(var('candidate'), string('_recompRandomReady'), undefined)
        setmember(random_slots, var('slot'), integer(0))
        discard(call('_recompShowOrdinaryChoice', var('slot'), integer(1)))
        action.label(next_grid)
        setvar('slot', lambda: (var('slot')(), action.op('Increment')))
        action.branch('BranchAlways', loop)
        action.label(done)
        ret()

    action.function('keyBackHandler', ['port'], back)
    return action


def write_header(destination):
    def emit(name, values, ctype):
        lines = [f'static const {ctype} {name}[] = {{']
        for start in range(0, len(values), 16):
            lines.append('    ' + ', '.join(str(value) for value in values[start:start + 16]) + ',')
        return '\n'.join([*lines, '};'])

    out = ['/* Generated from fighter_menu_random.py. No original movie data. */']
    out.append(emit('random_tile_pixels', pixels(), 'uint8_t'))
    for name, screen, initialize in (('selector', 'selector', False),
                                     ('team', 'team', True),
                                     ('team_outfits', 'team', False)):
        action = build_action(screen, initialize_team=initialize)
        binary = action.finish()
        fixups = sorted(at for at, *_ in action.literals + action.lists)
        out.append(emit(name + '_actions', binary, 'uint8_t'))
        out.append(emit(name + '_offsets', fixups, 'uint16_t'))
    Path(destination).write_text('\n\n'.join(out) + '\n', encoding='ascii')


if __name__ == '__main__':
    write_header(sys.argv[1])
