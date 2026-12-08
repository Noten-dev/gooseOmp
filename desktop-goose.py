import math
import os
import random
import struct
import time
from functools import lru_cache
from typing import NamedTuple, Optional

try:
    import cairo
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_foreign("cairo")
    from gi.repository import Gdk, Gio, GLib, Gtk
except (ImportError, ValueError):
    raise SystemExit("Нужны GTK 3 и PyGObject с Cairo (Debian: gir1.2-gtk-3.0 python3-gi-cairo).")

# Leave room for upward looks and hops as well as a fully extended bill.
HEADROOM = 24
WIDTH, HEIGHT = 118, 120
ANCHOR_X, ANCHOR_Y = WIDTH // 2, 55 + HEADROOM
DEPTH = 0.55
PECK_REACH, PECK_PERIOD = 34, 0.4
DONE_SECONDS = 4
HOP_SECONDS, SHAKE_SECONDS = 0.52, 0.48
IDLE_SPEED, HOME_SPEED, HOME_MARGIN = 82, 115, 14
NAP_SECONDS = 20
GRASS_STEP, GRASS_REACH = 16, 33
GRASS_BITE_PERIOD, GRASS_BITE_SECONDS = 0.70, 0.54
FORAGE_PHASES = {"spot_grass", "approach_grass", "graze"}
MAT_WIDTH, MAT_HEIGHT = 38, 15
SCENE_DELAY = 0.11
HOME_CORNERS = {"top-left": (0, 0), "top-right": (1, 0), "bottom-left": (0, 1), "bottom-right": (1, 1)}
GLANCE_SCENES = {"look", "rest", "think", "read"}
WAIT_SCENES = {"ask", "wait"}
HABITS = {"preen": 2.2, "balance": 2.8, "stretch": 1.7, "yawn": 2.1, "flap": 1.8, "peck": 2.4}
HONK_RATE = 16000
ROAM_SPEED = {"search": 100, "run": 200}
RIM = (0.78, 0.78, 0.78)
WHITE = (1, 1, 1)
ORANGE = (1, 0.64, 0)

# Each activity has a base neck pose (reach, drop), a prop position, and pixel frames.
ACTIVITIES = {
    "nap": ((-3, 23), (23, 25),
             ".....bb/......b/..b..b./...b.bb/..b..../..bb...",
             "....bb./.....b./.b..b../..b.bb./.b...../.bb...."),
    "think": ((0, 4), (36, 11),
              "....ddddddd..../..ddwwwwwwwdd../.dwwwwwwwwwwwd./dwwwbwbwbwwwwwd/dwwwwwwwwwwwwwd/"
              ".ddwwwwwwwwdd../...dddddddd..../..bb.........../..bb.........../b..............",
              "....ddddddd..../..ddwwwwwwwdd../.dwwwwwwwwwwwd./dwwwbwowbwwwwwd/dwwwwwwwwwwwwwd/"
              ".ddwwwwwwwwdd../...dddddddd..../..bb.........../..bb.........../b.............."),
    "reply": ((5, 15), (38, 60),
              ".ddddddddddddddd./dpppppppppppppppd/dpwpwpwpwpwpwpwpd/dpppppppppppppppd/"
              "dpwpwpwpwpwpwpwpd/dpppwwwwwwwwwpppd/dbbbbbbbbbbbbbbbd/.ddddddddddddddd.",
              ".ddddddddddddddd./dpppppppppppppppd/dpwpwpgpgpwpwpwpd/dpppppppppppppppd/"
              "dpwpwpwpwpgpwpwpd/dpppwwwwwwwwwpppd/dbbbbbbbbbbbbbbbd/.ddddddddddddddd."),
    "search": ((4, 3), (38, 47),
               ".......ddddd.../.....ddllllldd./....dlwwlllcccd/....dlwlllccccd/....dlcllcccccd/"
               "....dlcccccllcd/....dcllcccllcd/.....ddccccdd../....doodddd..../...doood......./"
               "..doood......../.doood........./.dood........../..dd...........",
               ".......ddddd.../.....ddllllldd./....dlllwwlcccd/....dllwllccccd/....dlcllcccccd/"
               "....dlcccccllcd/....dcllcccllcd/.....ddccccdd../....doodddd..../...doood......./"
               "..doood......../.doood........./.dood........../..dd..........."),
    "read": ((4, 16), (37, 58),
             "................./..dddddd.dddddd../.dbbbbbdbdbbbbbd./dbwwwwwwdwwwwwwbd/"
             "dbwddwdwdwddwdwbd/dbwwwwwwdwwwwwwbd/dbwddwwwdwddwwwbd/dbwwwwwwdwwwwwwbd/"
             "dbwgggwwdwwwwwwbd/.dbbbbbbdbbbbbbd./.ddddddd.ddddddd.",
             "................./..dddddd.dddddd../.dbbbbbdbdbbbbbd./dbwwwwwwdwwwwwwbd/"
             "dbwddwdwdwddwdwbd/dbwwwwwwdwwwwwwbd/dbwddwwwdwddwwwbd/dbwwwwwwdwwwwwwbd/"
             "dbwwwwwwdwwgggwbd/.dbbbbbbdbbbbbbd./.ddddddd.ddddddd.",
             ".........dw....../.......ddwwd...../..ddddddwwd.ddd../.dbwwwwwdwddwwbd./"
             "dbwddwdwdwwwwwwbd/dbwwwwwwdwwwwwwbd/dbwddwwwdwddwwwbd/dbwwwwwwdwwwwwwbd/"
             "dbwwwwwwdwwwwwwbd/.dbbbbbbdbbbbbbd./.ddddddd.ddddddd."),
    "edit": ((6, 14), (38, 59),
             "..dddddddddd...../..dwwwwwwwwd..dd./..dwwwwwwwwd.dood/..dwbdbdwwwddoood/"
             "..dwwwwwwwwdooood/..dwbdbdbwdooood./..dwwwwwwdooood../..dwbdbwdooood.../"
             "..dwwwwddoood..../..dwwwdwddod...../..dwwdwdddwd...../..dwwwgwwwwd...../..dddddddddd.....",
             "..dddddddddd...../..dwwwwwwwwd...../..dwwwwwwwwd..dd./..dwbdbdwwwd.dood/"
             "..dwwwwwwwwddoood/..dwbdbdbwddoood./..dwwwwwwdooood../..dwbdbwdooood.../"
             "..dwwwwddoood..../..dwwgdwddod...../..dwwdwdddwd...../..dwwgggwwwd...../..dddddddddd....."),
    "run": ((0, 0), (38, 12),
            ".ddddddddddddddd./dccclcccccccccccd/dcccccccccccccccd/ddddddddddddddddd/"
            "ddgdddddddddddddd/dddgddddddddddddd/ddgddggggggdddddd/ddddddddddddddddd/.ddddddddddddddd.",
            ".ddddddddddddddd./dccclcccccccccccd/dcccccccccccccccd/ddddddddddddddddd/"
            "ddgdddddddddddddd/dddgddddddddddddd/ddgddgggggggggddd/ddddddddddddddddd/.ddddddddddddddd."),
    "delegate": ((3, 8), (38, 56),
                 ".........dddd..../........doooood../........dowwood../........dowdodd../...dd...dowoooood/"
                 "..doooddoowwoood./..dooooowwwoddd../..dowoowwwod...../...dowooodd....../....ddddd......../"
                 ".....d.d........./....oo.oo........",
                 ".........dddd..../........doooood.c/........dowwoodc./........dowdodd.c/...dd...dowoooood/"
                 "..doooddoowwoood./..doooowowwoddd../..dowwwwwwod...../...dowooodd....../....ddddd......../"
                 ".....d.d........./....oo.oo........"),
    "ask": ((1, -6), (39, 13),
            ".ddddddddddd./dbbbbbbbbbbbd/dbwwbbbwwwbbd/dbwwbwwbwwbbd/dbwwwwbwwwbbd/dbwwwbwwwwbbd/"
            "dbwwwwwwwwbbd/dbwwwbwwwwbbd/.dbbbbbbbbbd./..dbddddddd../..dbd......../..dd.........",
            ".ddddddddddd./dbbbbbbbbbbbd/dbwwbbbwwwbbd/dbwwbwwbwwbbd/dbwwwwbwwwbbd/dbwwwbwwwwbbd/"
            "dbwwwwwwwwbbd/dbwwwcwwwwbbd/.dbbbbbbbbbd./..dbddddddd../..dbd......../..dd........."),
    "wait": ((1, 5), (37, 13),
             "...ddddddd.../..doooooood../.dowwwwwwwod./dowwwddwwwwod/dowwwddwwwwod/dowwwddwwwwod/"
             "dowwwwwwwwwod/dowwwddwwwwod/.dowwwwwwwod./..doooooood../...ddddddd...",
             "...ddddddd.../..doooooood../.dowwwwwwwod./dowwwbbwwwwod/dowwwbbwwwwod/dowwwbbwwwwod/"
             "dowwwwwwwwwod/dowwwbbwwwwod/.dowwwwwwwod./..doooooood../...ddddddd..."),
    "work": ((5, 9), (39, 25),
             ".....ddd...../..dd.dod.dd../.dooddoddood./.doooooooood./..doooooood../ddooodddooodd/"
             "doooddwddoood/ddooodddooodd/..doooooood../.doooooooood./.dooddoddood./..dd.dod.dd../.....ddd.....",
             "....dd.dd..../...dod.dod.../dddoodddooddd/doodooooodood/.doooooooood./..doodddood../"
             "..doddwddod../..doodddood../.doooooooood./doodooooodood/dddoodddooddd/...dod.dod.../....dd.dd...."),
    "done": ((1, 2), (23, 14),
             ".ddddddd./dwwwwwgwd/dwwwwggwd/dwgwggwwd/dwwggwwwd/.dd.dddd./..d......",
             ".ddddddd./dwwwwwgwd/dwwwwggwd/dwggggwwd/dwwggwwwd/.dd.dddd./..d......"),
}
PROP_COLORS = {
    "b": (0.32, 0.53, 0.85), "d": (0.21, 0.25, 0.36), "g": (0.35, 0.82, 0.63),
    "o": ORANGE, "p": (0.65, 0.48, 0.89), "w": (1, 0.97, 0.88),
    "c": (0.25, 0.71, 0.82), "l": (0.72, 0.95, 1),
    "v": (0.20, 0.46, 0.26),
}
BOOK_COVER = ".ddddddddddd./dbbbbbbbbbbbd/dbdbbbbbbbbbd/dbdbbwbbbbbbd/dbdbwwwwbbbbd/dbdbbbbbbbbbd/dbdwwwwwwwwbd/.ddddddddddd."
GRASS_FRAMES = (
    "...vg.../.v.vg.v./.vgvgvg./..vvvgv./g.vgvvg./.gvgvvg./..vvvv../...vv...",
    "......../.v....../.vg..vg./..vg.vg./..vgvvg./..vgvg../...vvv../...vv...",
    "......../......../.....vg./....vvg./....vg../...vvg../...vvv../...vv...",
)


def notify_completion(_source, result):
    try:
        bus = Gio.bus_get_finish(result)
    except GLib.Error:
        # The goose can still show its check mark without a session bus.
        return
    service = "org.freedesktop.Notifications"
    payload = GLib.Variant(
        "(susssasa{sv}i)",
        ("OMP Goose", 0, "dialog-information", "Задача завершена",
         "Агент OMP закончил работу. Ответ готов.", [], {}, -1),
    )
    bus.call(service, "/org/freedesktop/Notifications", service, "Notify",
             payload, None, Gio.DBusCallFlags.NONE, -1, None, None)


def ease(t):
    return t * t * (3 - 2 * t)


def envelope(age, duration, attack, release):
    return ease(max(0, min(1, age / attack, (duration - age) / release)))


def beat(age, start, duration):
    phase = (age - start) / duration
    return math.sin(math.pi * phase) ** 2 if 0 < phase < 1 else 0


@lru_cache(maxsize=1)
def honk_sample():
    # A short, falling, slightly raspy call. Signed 16-bit mono PCM.
    seconds = 0.24
    data = bytearray(round(HONK_RATE * seconds) * 2)
    phase = 0.0
    for i in range(len(data) // 2):
        t = i / HONK_RATE
        phase += math.tau * (345 - 440 * t + 21 * math.sin(75 * t)) / HONK_RATE
        voice = math.sin(phase) + 0.7 * math.sin(2 * phase) + 0.4 * math.sin(3 * phase)
        envelope = min(1, t / 0.021, (seconds - t) / 0.064)
        struct.pack_into("<h", data, 2 * i, round(2750 * envelope * voice))
    return GLib.Bytes.new(bytes(data))


def play_honk(player):
    flags = Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE
    try:
        process = Gio.Subprocess.new(
            [player, "--raw", "--format=s16le", f"--rate={HONK_RATE}", "--channels=1", "--volume=24576"], flags
        )
    except GLib.Error:
        return  # The optional local player is unavailable.
    process.communicate_async(honk_sample(), None, None)


class Curiosity:
    def __init__(self):
        self.anchor = None
        self.dwell_at = None
        self.look_at = -math.inf
        self.angle = 0
        self.next_sample = 0

    def update(self, now, active, pointer_position, x, y, heading):
        if not active:
            self.anchor = self.dwell_at = None
            return 0, 0

        if now >= self.next_sample:
            self.next_sample = now + 0.10
            position = pointer_position()
            px, py = position if position is not None else (x, y)
            dx, dy = px - x, py - y
            if not 16 ** 2 <= dx * dx + dy * dy <= 104 ** 2:
                self.anchor = self.dwell_at = None
            elif self.anchor is None or math.hypot(px - self.anchor[0], py - self.anchor[1]) > 7:
                self.anchor = (px, py)
                self.dwell_at = now
            elif self.dwell_at is not None and now - self.dwell_at >= 0.60 and now - self.look_at >= 3.2:
                turn = math.remainder(math.atan2(dy, dx) - heading, math.tau)
                self.angle = max(-1.15, min(1.15, turn))
                self.look_at, self.dwell_at = now, None

        age = now - self.look_at
        if age >= 1.16:
            return 0, 0
        amount = ease(max(0, min(1, age / 0.20, (1.16 - age) / 0.26)))
        return self.angle * amount, amount


class Body(NamedTuple):
    reach: float = 0
    drop: float = 0
    sit: float = 0
    look: float = 0
    rise: float = 0
    tuck: float = 0
    wing: float = 0
    eyes: float = 0
    gape: float = 0


class Prop(NamedTuple):
    scene: str
    frame: int
    opacity: float
    fold: float = 0
    offset_y: int = 0


class Pose(NamedTuple):
    heading: float
    feet: tuple
    effort: float
    peck: float
    body: Body
    prop: Optional[Prop]
    carried: bool
    grass: Optional[tuple[int, int]] = None


class Gait:
    def __init__(self, x, y):
        self.feet = [(x, y + 3, 0), (x, y - 3, 0)]
        self.next_foot = 0
        self.swing = None

    def advance(self, x, y, heading, speed, dt):
        if self.swing is None:
            dx, dy = math.cos(heading), math.sin(heading)
            for i in (self.next_foot, 1 - self.next_foot):
                side = 5 if i == 0 else -5
                tx, ty = x - dy * side, y + dx * side * DEPTH
                fx, fy, _ = self.feet[i]
                if math.hypot(tx - fx, ty - fy) <= 4:
                    continue
                duration = 0.145 - min(speed, 220) * 0.00033
                lead = min(15, speed * duration)
                self.swing = (i, fx, fy, tx + dx * lead, ty + dy * lead, duration)
                self.elapsed = 0
                break

        # Only the swinging foot moves; the other stays planted in desktop coordinates.
        if self.swing is not None:
            i, fx, fy, tx, ty, duration = self.swing
            self.elapsed += dt
            t = min(1, self.elapsed / duration)
            if t == 1:
                self.feet[i] = (tx, ty, 0)
                self.next_foot = 1 - i
                self.swing = None
            else:
                progress = ease(t)
                lift = (4 + min(speed, 200) * 0.012) * math.sin(math.pi * t)
                self.feet[i] = (fx + (tx - fx) * progress, fy + (ty - fy) * progress, lift)


def shadow_pattern():
    tile = cairo.ImageSurface(cairo.FORMAT_ARGB32, 2, 2)
    cr = cairo.Context(tile)
    cr.set_source_rgba(0.23, 0.23, 0.23, 0.65)
    cr.rectangle(0, 0, 1, 1)
    cr.rectangle(1, 1, 1, 1)
    cr.fill()
    pattern = cairo.SurfacePattern(tile)
    pattern.set_extend(cairo.EXTEND_REPEAT)
    return pattern


def capsule(cr, x1, y1, x2, y2, width):
    cr.set_line_width(width)
    cr.move_to(x1, y1)
    cr.line_to(x2, y2)
    cr.stroke()


@lru_cache(maxsize=None)
def activity_sprite(art):
    rows = art.split("/")
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 2 * len(rows[0]), 2 * len(rows))
    cr = cairo.Context(surface)
    cr.scale(2, 2)
    for y, row in enumerate(rows):
        for x, pixel in enumerate(row):
            if pixel != ".":
                cr.set_source_rgb(*PROP_COLORS[pixel])
                cr.rectangle(x, y, 1, 1)
                cr.fill()
    return surface


def draw_prop(cr, heading_x, prop):
    activity = ACTIVITIES[prop.scene]
    prop_x, prop_y = activity[1]
    art = activity[2 + prop.frame]
    if prop.fold >= 0.55:
        art = BOOK_COVER
    sprite = activity_sprite(art)
    cr.save()
    cr.translate(ANCHOR_X + (prop_x if heading_x >= 0 else -prop_x), HEADROOM + prop_y + prop.offset_y)
    if heading_x < 0 and prop.scene in ("search", "think"):
        cr.scale(-1, 1)
    if 0 < prop.fold < 0.55:
        cr.scale(1 - 0.28 * ease(prop.fold / 0.55), 1)
    cr.set_source_surface(sprite, -sprite.get_width() // 2, -sprite.get_height() // 2)
    cr.paint_with_alpha(prop.opacity)
    cr.restore()


def draw_goose(cr, shadow, pose):
    cr.set_operator(cairo.OPERATOR_CLEAR)
    cr.paint()
    cr.set_operator(cairo.OPERATOR_OVER)

    dx, dy = math.cos(pose.heading), math.sin(pose.heading)
    fx, fy = dx, dy * DEPTH
    pose_body = pose.body
    if pose_body.look:
        face = pose.heading + pose_body.look
        hx_dir, hy_dir = math.cos(face), math.sin(face)
    else:
        hx_dir, hy_dir = dx, dy
    head_depth = hy_dir * DEPTH
    x, y = ANCHOR_X, ANCHOR_Y
    if not pose.carried:
        cr.save()
        cr.translate(x, y)
        cr.scale(17, 5)
        cr.arc(0, 0, 1, 0, math.tau)
        cr.restore()
        cr.set_source(shadow)
        cr.fill()
    cr.save()
    cr.translate(0, -pose_body.rise)

    bob = 0
    if pose_body.sit < 1:
        cr.set_source_rgb(*ORANGE)
        for i, (foot_x, foot_y, lift) in enumerate(pose.feet):
            bob += lift * 0.35
            foot_y -= lift + 6 * pose_body.sit
            if i == 1 and pose_body.tuck:
                foot_x += (x - foot_x) * pose_body.tuck * 0.8
                foot_y -= 11 * pose_body.tuck
            if pose.carried:
                capsule(cr, x + (4 if i else -4), y - 10, foot_x, foot_y, 2)
            capsule(cr, foot_x - fx, foot_y - fy, foot_x + 2 * fx, foot_y + 2 * fy, 6)

    body_y = y - 14 - bob + 8 * pose_body.sit
    head_forward = 10 + 7 * pose.effort + 12 * pose.peck + pose_body.reach
    hx = x + head_forward * hx_dir
    hy = y - 35 - bob + head_forward * head_depth + 5 * pose.effort + 25 * pose.peck + pose_body.drop
    body = (x - 10 * fx, body_y - 10 * fy, x + 7 * fx, body_y + 7 * fy, 23)
    neck = (x + 7 * fx, body_y + 7 * fy, hx, hy, 12)
    head = (hx, hy, hx + 3 * hx_dir, hy + 3 * head_depth, 15)
    bill_x, bill_y = hx + 6 * hx_dir, hy + 6 * head_depth + 2
    tip_x, tip_y = hx + 12 * hx_dir, hy + 12 * head_depth + 2
    bill = (bill_x, bill_y, tip_x, tip_y, 10 - 3 * pose_body.gape)
    jaw = (bill_x, bill_y + 1, tip_x - hx_dir, tip_y + 8 * pose_body.gape, 5) if pose_body.gape else None

    cr.set_source_rgb(*RIM)
    for x1, y1, x2, y2, width in (body, neck, head, bill):
        capsule(cr, x1, y1, x2, y2, width + 2)
    if jaw:
        capsule(cr, *jaw[:4], jaw[4] + 2)
    if hy_dir < 0:
        cr.set_source_rgb(*ORANGE)
        capsule(cr, *bill)
        if jaw:
            capsule(cr, *jaw)
    cr.set_source_rgb(*WHITE)
    for piece in (body, neck, head):
        capsule(cr, *piece)
    if pose_body.wing:
        wing = pose_body.wing
        x1, y1 = x - 3 * fx, body_y + 3 - 3 * fy
        x2, y2 = x - (10 + 9 * max(0, wing)) * fx, y1 - 5 * fy - 11 * wing
        cr.set_source_rgb(*RIM)
        capsule(cr, x1, y1, x2, y2, 8)
        cr.set_source_rgb(*WHITE)
        capsule(cr, x1, y1, x2, y2, 6)
    if hy_dir >= 0:
        cr.set_source_rgb(*ORANGE)
        capsule(cr, *bill)
        if jaw:
            capsule(cr, *jaw)

    cr.set_source_rgb(0.07, 0.07, 0.07)
    for side in (-1, 1):
        if hy_dir + side * hx_dir <= 0.15:
            continue
        ex = hx + 3 * hx_dir - side * hy_dir * 5
        ey = hy + 3 * head_depth + side * hx_dir * 5 * DEPTH - 3
        radius = 1.5
        eye_height = 2 * radius - 2 * pose_body.eyes
        cr.rectangle(ex - radius, ey - eye_height / 2, 2 * radius, eye_height)
        cr.fill()
    cr.restore()

    if pose.prop:
        draw_prop(cr, dx, pose.prop)


def overlay_window(title, width, height, layer_shell=None, monitor=None):
    window = Gtk.Window(title=title, decorated=False, resizable=layer_shell is not None)
    window.set_size_request(width, height)
    window.set_app_paintable(True)
    window.set_accept_focus(False)
    window.set_focus_on_map(False)
    if layer_shell is None:
        window.set_keep_above(True)
        window.set_skip_taskbar_hint(True)
        window.set_skip_pager_hint(True)
        window.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
    else:
        layer_shell.init_for_window(window)
        layer_shell.set_namespace(window, "omp-goose")
        layer_shell.set_monitor(window, monitor)
        layer_shell.set_layer(window, layer_shell.Layer.TOP)
        layer_shell.set_keyboard_mode(window, layer_shell.KeyboardMode.NONE)
        # Stretch to the work area and leave the compositor's reserved space alone.
        for edge in (layer_shell.Edge.TOP, layer_shell.Edge.BOTTOM, layer_shell.Edge.LEFT, layer_shell.Edge.RIGHT):
            layer_shell.set_anchor(window, edge, True)
    visual = window.get_screen().get_rgba_visual()
    if visual:
        window.set_visual(visual)
    return window


def mat_sprite():
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, MAT_WIDTH, MAT_HEIGHT)
    cr = cairo.Context(surface)
    cr.rectangle(3, 1, MAT_WIDTH - 6, MAT_HEIGHT - 2)
    cr.set_source_rgb(0.25, 0.33, 0.32)
    cr.fill()
    cr.rectangle(4, 2, MAT_WIDTH - 8, MAT_HEIGHT - 4)
    cr.set_source_rgb(0.39, 0.54, 0.45)
    cr.fill()
    for y in range(3, MAT_HEIGHT - 2, 3):
        cr.rectangle(0, y, MAT_WIDTH, 1)
    cr.set_source_rgb(0.66, 0.66, 0.47)
    cr.fill()
    return surface


def mat_position(x, y):
    return round(x + ANCHOR_X - MAT_WIDTH / 2), round(y + ANCHOR_Y + 2 - MAT_HEIGHT / 2)


class HomeMat:
    def __init__(self, shaped):
        self.window = overlay_window("OMP Goose Mat", MAT_WIDTH, MAT_HEIGHT)
        self.surface = mat_sprite()
        self.window.connect("draw", self.draw)
        self.window.realize()
        window = self.window.get_window()
        if shaped:
            window.shape_combine_region(Gdk.cairo_region_create_from_surface(self.surface), 0, 0)
        window.input_shape_combine_region(cairo.Region(), 0, 0)

    def draw(self, _widget, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(self.surface)
        cr.paint()
        return True

    def place(self, x, y):
        self.window.move(*mat_position(x, y))
        self.window.show()


class Goose:
    def __init__(self, display, layer_shell=None):
        self.wayland = layer_shell is not None
        seat = display.get_default_seat()
        self.pointer = seat.get_pointer() if seat else None
        if self.wayland:
            self.monitor = display.get_primary_monitor() or display.get_monitor(0)
            if self.monitor is None:
                raise SystemExit("В сеансе Wayland не найден монитор.")
            geometry = self.monitor.get_geometry()
            self.bounds = Gdk.Rectangle()
            self.bounds.width, self.bounds.height = geometry.width, geometry.height
            x, y = (geometry.width - WIDTH) / 2, (geometry.height - HEIGHT) / 2
        else:
            x, y = self.pointer_position() or (0, 0)
            self.monitor = display.get_monitor_at_point(x, y)
            self.bounds = self.monitor.get_workarea()
            x, y = x + 24, y + 24
        self.window = overlay_window("OMP Goose", WIDTH, HEIGHT, layer_shell, self.monitor)
        self.window.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.BUTTON1_MOTION_MASK
        )
        screen = self.window.get_screen()
        self.shaped = not self.wayland and (not screen.get_rgba_visual() or not screen.is_composited())
        self.scene = "idle"
        self.pending_scene = None
        self.heading = 0
        self.speed = 0
        self.feed_heading = 0
        self.feed_target = None
        self.fed_at = -math.inf
        self.drag_offset = None
        self.carried_at = self.dropped_at = -math.inf
        self.curiosity = Curiosity()
        self.ask_heading = 0
        self.rest_until = self.roam_until = 0
        self.done_at = -math.inf
        self.home = self.mat = None
        self.return_home = False
        self.player = None
        self.quiet = False
        self.reaction = None
        self.last = time.monotonic()
        self.blink_at = self.last + random.uniform(2, 5)
        self.commands = b""
        self.last_habit = None
        self.set_idle("pause", self.last, 0.55)
        self.visual = None
        self.visual_since = self.last
        self.transition_body = self.body = Body()
        self.transition_prop = None
        self.transition_duration = 0.22

        self.x, self.y = self.clamp(x, y)
        self.target = self.x, self.y
        self.gait = Gait(self.x + ANCHOR_X, self.y + ANCHOR_Y)
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, WIDTH, HEIGHT)
        self.cr = cairo.Context(self.surface)
        self.cr.set_antialias(cairo.ANTIALIAS_NONE)
        self.cr.set_line_cap(cairo.LINE_CAP_ROUND)
        self.shadow = shadow_pattern()
        self.pose = None
        self.shape_region = None
        self.input_region = None
        self.drawn_position = self.position()
        self.ready = False
        self.window.connect("button-press-event", self.drag_start)
        self.window.connect("motion-notify-event", self.drag_move)
        self.window.connect("button-release-event", self.drag_release)
        self.window.connect("grab-broken-event", self.drag_cancel)
        self.window.connect("draw", self.draw)
        self.window.connect("destroy", lambda *_: Gtk.main_quit())
        if self.wayland:
            self.window.connect("size-allocate", self.resize_overlay)
        else:
            self.window.move(*self.position())
        self.window.realize()
        self.update_pose(self.last, 0)
        self.window.show_all()
        GLib.timeout_add(16, self.tick)
        GLib.unix_fd_add_full(GLib.PRIORITY_DEFAULT, 0, GLib.IO_IN | GLib.IO_HUP, self.receive)

    def pointer_position(self):
        if self.pointer is None:
            return None
        if self.wayland:
            window, x, y = self.pointer.get_window_at_position()
            if window is None or window != self.window.get_window():
                return None
        else:
            _, x, y = self.pointer.get_position()
        return x, y

    def clamp(self, x, y):
        b = self.bounds
        return (min(max(x, b.x), max(b.x, b.x + b.width - WIDTH)),
                min(max(y, b.y), max(b.y, b.y + b.height - HEIGHT)))

    def position(self):
        return round(self.x), round(self.y)

    def set_position(self, x, y):
        old = self.position()
        self.x, self.y = x, y
        if not self.wayland and self.position() != old:
            self.window.move(*self.position())

    def resize_overlay(self, _widget, size):
        if (size.width, size.height) == (self.bounds.width, self.bounds.height):
            return
        self.bounds.width, self.bounds.height = size.width, size.height
        if not self.ready:
            # GTK can allocate a provisional window before the compositor configures the layer.
            self.x, self.y = self.clamp((size.width - WIDTH) / 2, (size.height - HEIGHT) / 2)
            self.target = self.x, self.y
            self.gait = Gait(self.x + ANCHOR_X, self.y + ANCHOR_Y)
        else:
            self.set_position(*self.clamp(self.x, self.y))
            self.target = self.clamp(*self.target)
            if self.feed_target is not None:
                self.feed_target = self.clamp(*self.feed_target)
            if self.idle_phase == "home":
                self.start_home(time.monotonic())
            elif self.idle_phase == "settle":
                self.target = self.home_target()
            self.update_mat()
        if self.input_region is not None:
            self.redraw_overlay(None)

    def update_monitor(self, x, y):
        monitor = self.window.get_display().get_monitor_at_point(x, y)
        bounds = monitor.get_workarea()
        previous = self.bounds
        self.bounds = bounds
        if monitor != self.monitor or (bounds.x, bounds.y, bounds.width, bounds.height) != (
            previous.x, previous.y, previous.width, previous.height
        ):
            self.monitor = monitor
            self.update_mat()

    def drag_start(self, _widget, event):
        if event.button != 1 or event.type != Gdk.EventType.BUTTON_PRESS:
            return False
        if self.wayland:
            x, y = self.position()
            self.drag_offset = (event.x - x, event.y - y)
        else:
            self.drag_offset = (event.x, event.y)
        self.carried_at = time.monotonic()
        self.return_home = False
        self.speed = 0
        self.feed_target = None
        self.fed_at = -math.inf
        self.update_pose(self.carried_at, 0)
        return True

    def drag_move(self, _widget, event):
        if self.drag_offset is None:
            return False
        dx, dy = self.drag_offset
        if self.wayland:
            self.set_position(*self.clamp(event.x - dx, event.y - dy))
        else:
            self.update_monitor(event.x_root, event.y_root)
            self.set_position(event.x_root - dx, event.y_root - dy)
        return True

    def drag_release(self, _widget, event):
        if event.button != 1 or self.drag_offset is None:
            return False
        if self.wayland:
            self.finish_drag(event.x, event.y)
        else:
            self.finish_drag(event.x_root, event.y_root)
        return True

    def drag_cancel(self, _widget, event):
        if not event.keyboard and self.drag_offset is not None:
            dx, dy = self.drag_offset
            x, y = self.pointer_position() or (self.x + dx, self.y + dy)
            self.finish_drag(x, y)
        return False

    def finish_drag(self, x, y):
        dx, dy = self.drag_offset
        self.drag_offset = None
        if not self.wayland:
            self.update_monitor(x, y)
        self.set_position(*self.clamp(x - dx, y - dy))
        self.target = self.activity_target() if self.scene in ROAM_SPEED else (self.x, self.y)
        self.gait = Gait(self.x + ANCHOR_X, self.y + ANCHOR_Y)
        self.dropped_at = time.monotonic()
        self.rest_until = self.dropped_at + 0.65
        self.set_idle("pause", self.dropped_at, 0.85)

    def roam(self):
        b = self.bounds
        return self.clamp(random.uniform(b.x, b.x + b.width - WIDTH),
                          random.uniform(b.y, b.y + b.height - HEIGHT))

    def home_target(self):
        right, bottom = self.home
        b = self.bounds
        return self.clamp(
            b.x + (b.width - WIDTH - HOME_MARGIN if right else HOME_MARGIN),
            b.y + (b.height - HEIGHT - HOME_MARGIN if bottom else HOME_MARGIN),
        )

    def update_mat(self):
        if self.wayland:
            if self.home is not None and self.mat is None:
                self.mat = mat_sprite()
            self.window.queue_draw()
            return
        if self.home is None:
            if self.mat and self.mat.window.get_visible():
                self.window.set_transient_for(None)
                self.mat.window.hide()
            return
        if self.mat is None:
            self.mat = HomeMat(self.shaped)
        showing = not self.mat.window.get_visible()
        if showing:
            # Keep the goose above its mat even when the WM reparents both windows.
            self.window.set_transient_for(self.mat.window)
        self.mat.place(*self.home_target())
        if showing:
            # A bare X server has no WM to honor the transient relationship.
            self.mat.window.get_window().restack(self.window.get_window(), False)

    def local_roam(self):
        left, top = self.clamp(self.x - 280, self.y - 190)
        right, bottom = self.clamp(self.x + 280, self.y + 190)
        x, y = random.uniform(left, right), random.uniform(top, bottom)
        if math.hypot(x - self.x, y - self.y) < 70:
            x = right if self.x - left < right - self.x else left
            y = bottom if self.y - top < bottom - self.y else top
        return x, y

    def set_idle(self, phase, now, duration=0):
        self.idle_phase, self.idle_since, self.idle_until = phase, now, now + duration

    def start_home(self, now):
        x, y = self.home_target()
        right, _ = self.home
        self.target = self.clamp(x + (-12 if right else 12), y)
        self.set_idle("home", now)

    def start_forage(self, now):
        left, y = self.clamp(self.x - GRASS_STEP, self.y)
        right, _ = self.clamp(self.x + GRASS_STEP, self.y)
        before, after = self.x - left, right - self.x
        if max(before, after) < GRASS_STEP / 2:
            return False
        if min(before, after) >= GRASS_STEP:
            self.forage_side = random.choice((-1, 1))
        else:
            self.forage_side = 1 if after >= before else -1
        self.target = (right if self.forage_side > 0 else left), y
        self.set_idle("spot_grass", now, 0.68)
        return True

    def advance_idle(self, now, dt):
        phase = self.idle_phase
        if self.return_home:
            self.return_home = False
            self.start_home(now)
            phase = "home"
        if phase in ("walk", "home", "settle"):
            speed = HOME_SPEED if phase == "home" else 31 if phase == "settle" else IDLE_SPEED
            if self.move(self.target, speed, dt):
                if phase == "home":
                    self.target = self.home_target()
                    self.set_idle("settle", now)
                elif phase == "settle":
                    self.set_idle("nap", now, NAP_SECONDS)
                else:
                    self.set_idle("look", now, random.uniform(1.3, 2.2))
            return
        if phase == "approach_grass":
            if self.move(self.target, 40, dt):
                self.set_idle("graze", now, 2.95)
            return
        self.speed = 0
        if now < self.idle_until:
            return
        if phase == "look":
            choice = random.random()
            if self.home is not None and choice < 0.18:
                self.start_home(now)
            elif choice < 0.45:
                habit = random.choice([name for name in HABITS if name != self.last_habit])
                self.last_habit = habit
                self.set_idle(habit, now, HABITS[habit])
            elif choice < 0.58:
                self.set_idle("nap", now, NAP_SECONDS)
            elif choice >= 0.82 or not self.start_forage(now):
                self.set_idle("rest", now, random.uniform(1.7, 3.2))
        elif phase == "spot_grass":
            self.set_idle("approach_grass", now)
        else:
            self.target = self.local_roam()
            self.set_idle("walk", now)

    def change_scene(self, scene, now):
        self.pending_scene = None
        if scene == self.scene:
            return
        self.scene = scene
        self.done_at = -math.inf
        self.return_home = False
        self.speed = 0
        if scene != "idle" and self.reaction and self.reaction[0] == "cancelled":
            self.reaction = None
        if scene == "idle":
            self.set_idle("pause", now, 0.50)
        elif scene in WAIT_SCENES:
            self.reaction = None
            if scene == "ask" and not self.quiet:
                self.face_pointer()
        elif scene in ROAM_SPEED:
            self.roam_until = now
            self.target = self.activity_target()

    def face_pointer(self):
        position = self.pointer_position()
        if position is None:
            self.ask_heading = 0 if math.cos(self.heading) >= 0 else math.pi
        else:
            x, y = position
            self.ask_heading = math.atan2(y - self.y - ANCHOR_Y, x - self.x - ANCHOR_X)

    def queue_scene(self, scene, now):
        if scene == self.scene or scene in WAIT_SCENES:
            self.change_scene(scene, now)
        else:
            if self.pending_scene is None:
                self.scene_due = now + SCENE_DELAY
            self.pending_scene = scene

    def complete(self, now, long_task):
        self.change_scene("idle", now)
        self.reaction = None
        self.done_at = None
        self.set_idle("pause", now)
        self.return_home = long_task and self.home is not None and not self.quiet
        if not self.quiet:
            Gio.bus_get(Gio.BusType.SESSION, None, self.completion_notification)

    def completion_notification(self, source, result):
        if not self.quiet:
            notify_completion(source, result)

    def completing(self, now):
        return self.done_at is None or now - self.done_at < HOP_SECONDS + DONE_SECONDS

    def set_quiet(self, quiet, now):
        if quiet != self.quiet:
            self.quiet = quiet
            self.curiosity = Curiosity()
            self.return_home = False
            self.set_idle("pause", now, 0.65)
            if not quiet and self.scene == "ask":
                self.face_pointer()
            if self.feed_target is None:
                self.speed = 0

    def receive(self, fd, _condition):
        data = os.read(fd, 4096)
        if not data:
            Gtk.main_quit()
            return False
        lines = (self.commands + data).split(b"\n")
        self.commands = lines.pop()
        now = time.monotonic()
        for line in lines:
            if line == b"feed":
                if self.drag_offset is not None:
                    continue
                position = self.pointer_position()
                if position is None:
                    self.feed_heading = self.heading
                    self.start_peck(now)
                    continue
                x, y = position
                dx, dy = x - self.x - ANCHOR_X, y - self.y - ANCHOR_Y
                self.feed_heading = math.atan2(dy, dx) if dx or dy else self.heading
                self.feed_target = self.clamp(
                    x - ANCHOR_X - PECK_REACH * math.cos(self.feed_heading),
                    y - ANCHOR_Y - PECK_REACH * DEPTH * math.sin(self.feed_heading),
                )
                self.fed_at = -math.inf
                self.rest_until = 0
            elif line in (b"done", b"done long"):
                self.complete(now, line == b"done long")
            elif line == b"cancelled":
                self.change_scene("idle", now)
                self.done_at = -math.inf
                self.return_home = False
                self.speed = 0
                self.set_idle("pause", now, 1.25)
                self.reaction = "cancelled", now
            elif line == b"checked" and self.scene not in WAIT_SCENES and not self.completing(now):
                self.reaction = "checked", now
            elif line.startswith(b"home "):
                home = HOME_CORNERS.get(line[5:].decode("ascii", "replace"))
                if home != self.home:
                    self.home = home
                    if home is None:
                        self.return_home = False
                    if self.idle_phase in ("home", "settle"):
                        if home is None:
                            self.speed = 0
                            self.set_idle("pause", now, 0.35)
                        else:
                            self.start_home(now)
                    self.update_mat()
            elif line in (b"sound on", b"sound off"):
                self.player = GLib.find_program_in_path("paplay") if line == b"sound on" else None
            elif line in (b"quiet on", b"quiet off"):
                self.set_quiet(line == b"quiet on", now)
            else:
                scene = line.decode("ascii", "replace")
                if scene == "idle" or scene in ACTIVITIES and scene not in ("nap", "done"):
                    self.queue_scene(scene, now)
        return True

    def apply_shape(self, region, has_grass):
        window = self.window.get_window()
        if self.shaped and has_grass:
            # Keep the grass visible in the bounding shape but out of the input shape.
            if self.input_region is None or not self.input_region.equal(region):
                window.input_shape_combine_region(region, 0, 0)
                self.input_region = region
            region = Gdk.cairo_region_create_from_surface(self.surface)
        elif self.input_region is not None:
            window.input_shape_combine_region(cairo.Region(cairo.RectangleInt(0, 0, WIDTH, HEIGHT)), 0, 0)
            self.input_region = None
        # Animation can change colors without changing the X11 window mask.
        if self.shape_region is not None and self.shape_region.equal(region):
            return
        self.shape_region = region
        if self.shaped:
            window.shape_combine_region(region, 0, 0)
        else:
            window.input_shape_combine_region(region, 0, 0)

    def draw(self, _widget, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        if self.wayland:
            cr.set_source_rgba(0, 0, 0, 0)
            cr.paint()
            cr.set_operator(cairo.OPERATOR_OVER)
            if self.home is not None and self.mat is not None:
                cr.set_source_surface(self.mat, *mat_position(*self.home_target()))
                cr.paint()
            cr.set_source_surface(self.surface, *self.position())
        else:
            cr.set_source_surface(self.surface)
        cr.paint()
        if not self.ready:
            self.ready = True
            print("ready", flush=True)
        return True

    def redraw_overlay(self, region):
        x, y = self.position()
        moved = (x, y) != self.drawn_position
        if region is not None and (self.input_region is None or not self.input_region.equal(region)):
            self.input_region = region
        elif not moved:
            if region is not None:
                self.window.queue_draw_area(x, y, WIDTH, HEIGHT)
            return
        # The input region follows the sprite. Transparent pixels, the mat and the grass pass clicks through.
        translated = self.input_region.copy()
        translated.translate(x, y)
        self.window.get_window().input_shape_combine_region(translated, 0, 0)
        if moved:
            self.window.queue_draw_area(*self.drawn_position, WIDTH, HEIGHT)
            self.drawn_position = (x, y)
        self.window.queue_draw_area(x, y, WIDTH, HEIGHT)

    def turn(self, heading, dt):
        delta = math.remainder(heading - self.heading, math.tau)
        turn = max(-10 * dt, min(10 * dt, delta))
        self.heading = math.remainder(self.heading + turn, math.tau)
        return delta - turn

    def move(self, target, limit, dt):
        dx, dy = target[0] - self.x, target[1] - self.y
        remaining = math.hypot(dx, dy)
        if remaining < 1:
            self.set_position(*target)
            self.speed = 0
            return True

        angle_error = self.turn(math.atan2(dy, dx), dt)
        acceleration = 900
        goal = min(limit, math.sqrt(2 * acceleration * remaining)) * max(0.25, math.cos(angle_error))
        change = acceleration * dt
        self.speed += max(-change, min(change, goal - self.speed))
        travel = min(remaining, self.speed * dt)
        self.set_position(self.x + travel * dx / remaining, self.y + travel * dy / remaining)
        return False

    def activity_target(self):
        return self.local_roam() if self.scene == "search" else self.roam()

    def activity_pose(self, scene, age):
        reach, drop = ACTIVITIES[scene][0]
        frame = int(age * 2) % 2
        look = rise = wing = eyes = offset_y = 0
        opacity = 1
        if scene == "read":
            page = age % 3.4
            scan = ease(min(1, page / 2.6)) - ease(max(0, (page - 2.8) / 0.6))
            turn = beat(page, 2.65, 0.7)
            look = (scan - 0.5) * 0.52
            drop += 2 * scan - 6 * turn
            wing = 0.72 * turn
            frame = 2 if turn > 0.28 else int(scan > 0.52)
        elif scene == "reply":
            phrase = age % 1.7
            tap = max(beat(phrase, 0.05, 0.28), beat(phrase, 0.37, 0.28), beat(phrase, 0.69, 0.29))
            reach += 2 * tap
            drop += 5 * tap - 3 * beat(phrase, 1.02, 0.61)
            wing = -0.5 * tap
            frame = int(tap > 0.45)
        elif scene == "edit":
            stroke = age % 2.1
            writing = beat(stroke, 0, 0.93)
            review = beat(stroke, 1.03, 1)
            reach += 4 * writing
            drop += 4 * writing - 5 * review
            look = 0.24 * (writing - review)
            wing = 0.48 * writing
            frame = int(stroke >= 0.82)
        elif scene == "think":
            thought = age % 3.5
            lift = beat(thought, 0.35, 2.1)
            look = 0.58 * lift
            drop += -8 * lift + 5 * beat(thought, 2.65, 0.48)
            frame = int(thought >= 2.5)
        elif scene == "search":
            scan = math.sin(math.tau * age / 1.65)
            inspect = 1 - min(1, self.speed / ROAM_SPEED["search"])
            look = (0.25 + 0.5 * inspect) * scan
            drop += 11 * inspect + 2 * scan
            frame = int(scan >= 0)
            offset_y = round(6 * inspect + 2 * scan)
        elif scene == "run":
            pace = self.speed / ROAM_SPEED["run"]
            reach += 4 * pace
            drop += 7 * pace
            wing = (0.18 + 0.35 * math.sin(math.tau * age * 3.6)) * pace
            frame = int(age * 7) % 2
        elif scene == "delegate":
            call = age % 2.65
            wave = max(beat(call, 0.18, 0.43), beat(call, 0.68, 0.49))
            wing = 1.1 * wave
            drop -= 6 * wave
            frame = int(call >= 0.85)
        elif scene == "nap":
            dream = age % 2.4
            breath = math.sin(math.tau * age / 3.8)
            rise, drop, eyes = 0.9 * breath, drop - 0.65 * breath, 1
            offset_y = -round(8 * dream / 2.4)
            opacity = envelope(dream, 2.4, 0.35, 0.48)
            frame = int(age / 2.4) % 2
        elif scene == "work":
            pulse = beat(age % 1.9, 0.15, 0.95)
            drop += 4 * pulse
            wing = 0.42 * pulse
        else:
            drop += math.sin(math.tau * age / 2.3)
        body = Body(reach, drop, float(scene not in ROAM_SPEED), look, rise, wing=wing, eyes=eyes)
        return body, Prop(scene, frame, opacity, offset_y=offset_y)

    def animate_body(self, visual, now, dt):
        if visual != self.visual:
            self.transition_body = self.body
            self.transition_prop = self.pose.prop if self.pose else None
            book = self.transition_prop and self.transition_prop.scene == "read"
            self.transition_duration = 0.14 if visual in WAIT_SCENES else 0.33 if book else 0.22
            self.visual, self.visual_since = visual, now
        age = now - self.visual_since
        prop = grass = None
        body = Body()
        if visual in ACTIVITIES:
            if visual not in ROAM_SPEED:
                heading = self.ask_heading if visual == "ask" and not self.quiet else (
                    0 if math.cos(self.heading) >= 0 else math.pi
                )
                self.turn(heading, dt)
            body, prop = self.activity_pose(visual, age)
        elif visual in ("walk", "home"):
            stride = math.sin(math.tau * age / 2.9)
            body = Body(1.2 * stride, 1.4 * stride, look=0.28 * stride)
        elif visual == "pause":
            body = Body(drop=0.85 * math.sin(math.tau * age / 3))
        elif visual == "look":
            scan = math.sin(math.tau * (now - self.idle_since) / 2.3)
            body = Body(1 + 1.5 * abs(scan), -3 - 3 * abs(scan), look=0.84 * scan)
        elif visual in FORAGE_PHASES:
            self.turn(0 if self.forage_side > 0 else math.pi, dt)
            forage_age = now - self.idle_since
            eaten = 0
            if visual == "spot_grass":
                perk = beat(forage_age, 0, 0.68)
                body = Body(4 * perk, 8 - 13 * perk)
            elif visual == "approach_grass":
                body = Body(5, 10)
            else:
                bite_age = forage_age - 0.24
                bite = int(max(0, bite_age) / GRASS_BITE_PERIOD)
                phase = bite_age - bite * GRASS_BITE_PERIOD
                peck = beat(phase, 0, GRASS_BITE_SECONDS) if bite < len(GRASS_FRAMES) else 0
                eaten = bite + (phase >= GRASS_BITE_SECONDS / 2)
                pleased = beat(forage_age, 2.22, 0.67)
                body = Body(11 * peck - 2 * pleased, 5 + 27 * peck - 11 * pleased,
                            wing=0.72 * pleased, eyes=0.72 * pleased, gape=0.5 * peck)
            if eaten < len(GRASS_FRAMES):
                # The patch stays put on the desktop as the goose takes a few steps.
                x = ANCHOR_X + round(self.target[0]) - round(self.x) + self.forage_side * GRASS_REACH
                grass = (x, eaten)
        elif visual == "rest":
            breath = math.sin(math.tau * age / 3.4)
            body = Body(-1, 9 - 1.4 * breath, 0.9, rise=0.8 * breath, eyes=0.48 + 0.3 * breath)
        elif visual == "settle":
            body = Body(-1, 5, 0.23)
        elif visual in HABITS:
            habit_age = now - self.idle_since
            amount = envelope(habit_age, HABITS[visual], 0.34, 0.36)
            if visual == "preen":
                stroke = math.sin(math.tau * 2.35 * habit_age)
                body = Body(2 * amount, (16 + 4 * stroke) * amount,
                            look=(2.45 + 0.14 * stroke) * amount, wing=(0.24 + 0.11 * stroke) * amount)
            elif visual == "balance":
                body = Body(-amount, 4 * amount, look=0.14 * amount,
                            rise=1.2 * amount, tuck=amount)
            elif visual == "stretch":
                body = Body(6 * amount, -10 * amount, rise=1.6 * amount, wing=0.75 * amount)
            elif visual == "yawn":
                yawn = beat(habit_age, 0.25, 1.55)
                body = Body(2 * yawn, -8 * yawn, 0.35 * amount, eyes=0.85 * yawn, gape=yawn)
            elif visual == "flap":
                stroke = math.sin(math.tau * 2.15 * habit_age)
                body = Body(drop=4 * amount, sit=0.2 * amount, look=0.14 * stroke * amount,
                            wing=1.05 * stroke * amount)
            elif visual == "peck":
                peck = max(beat(habit_age, 0.28, 0.62), beat(habit_age, 1.17, 0.67))
                body = Body(10 * peck, 32 * peck, 0.25 * peck, look=0.42 * amount * (1 - peck))

        if age < self.transition_duration:
            t = age / self.transition_duration
            blend = ease(t)
            body = Body(*(old + (new - old) * blend for old, new in zip(self.transition_body, body)))
            old = self.transition_prop
            if old:
                swap_at = 0.68 if old.scene == "read" else 0.50
                if t < swap_at:
                    progress = t / swap_at
                    if old.scene == "read":
                        opacity = old.opacity * ease(min(1, (1 - progress) / 0.34))
                        fold = old.fold + (1 - old.fold) * ease(min(1, progress / 0.68))
                        prop = Prop(old.scene, old.frame, opacity, fold)
                    else:
                        prop = old._replace(opacity=old.opacity * (1 - ease(progress)))
                elif prop:
                    prop = prop._replace(opacity=prop.opacity * ease((t - swap_at) / (1 - swap_at)))
            elif prop:
                prop = prop._replace(opacity=prop.opacity * blend)
        self.body = body
        return body, prop, grass

    def update_pose(self, now, dt):
        feeding_age, drop_age = now - self.fed_at, now - self.dropped_at
        carried = self.drag_offset is not None
        visual = None
        peck = look = rise = drop = wing = 0
        if now >= self.blink_at + 0.12:
            self.blink_at = now + random.uniform(2, 5)
        if carried:
            swing = (now - self.carried_at) * math.tau * 2.4
            shift = 4 * math.sin(swing)
            lift = 2 * math.cos(swing)
            feet = ((ANCHOR_X - 4 + shift, ANCHOR_Y + 7 + lift, 0),
                    (ANCHOR_X + 4 - shift, ANCHOR_Y + 5 - lift, 0))
            rise = 2 + math.sin(swing)
        else:
            if feeding_age < 2 * PECK_PERIOD:
                self.turn(self.feed_heading, dt)
                peck = math.sin(math.pi * feeding_age / PECK_PERIOD) ** 2
            elif drop_age < SHAKE_SECONDS and self.feed_target is None:
                progress = drop_age / SHAKE_SECONDS
                look = 0.68 * math.sin(math.tau * 2 * progress) * (1 - progress)
                rise = 3 * math.sin(math.pi * progress)
            elif self.feed_target is None:
                if self.scene != "idle":
                    visual = self.scene
                elif self.done_at is not None and self.completing(now):
                    age = now - self.done_at
                    if age < HOP_SECONDS and not self.quiet:
                        rise = 12 * math.sin(math.pi * age / HOP_SECONDS)
                        drop = -rise * 0.25
                    else:
                        visual = "done"
                elif self.quiet:
                    visual = "rest"
                else:
                    visual = self.idle_phase
            self.gait.advance(self.x + ANCHOR_X, self.y + ANCHOR_Y, self.heading, self.speed, dt)
            feet = tuple((x - self.x, y - self.y, lift) for x, y, lift in self.gait.feet)

        body, prop, grass = self.animate_body(visual, now, dt)
        curious, attention = self.curiosity.update(
            now, not self.quiet and visual in GLANCE_SCENES, self.pointer_position,
            self.x + ANCHOR_X, self.y + ANCHOR_Y, self.heading,
        )
        look += curious
        drop -= (10 if visual in ("look", "rest") else 6) * attention
        if self.reaction and not carried and not self.completing(now) and self.scene not in WAIT_SCENES:
            reaction, started = self.reaction
            age = now - started
            if reaction == "checked":
                if age < 0.68:
                    drop += 7 * math.sin(math.pi * age / 0.34) ** 2
                else:
                    self.reaction = None
            elif age < 1.25:
                amount = envelope(age, 1.25, 0.22, 0.38)
                drop += 10 * amount
                wing = -0.85 * amount
            else:
                self.reaction = None

        body = Body(round(body.reach * 4) / 4, round((body.drop + drop) * 4) / 4, round(body.sit, 2),
                    round(body.look + look, 2), round((body.rise + rise) * 2) / 2, round(body.tuck, 2),
                    round(body.wing + wing, 2), 1 if now >= self.blink_at else round(body.eyes, 2),
                    round(body.gape, 2))
        pose = Pose(self.heading, feet, self.speed / 230, peck, body, prop, carried, grass)
        region = None
        if pose != self.pose:
            self.pose = pose
            draw_goose(self.cr, self.shadow, pose)
            region = Gdk.cairo_region_create_from_surface(self.surface)
            if grass:
                x, frame = grass
                sprite = activity_sprite(GRASS_FRAMES[frame])
                self.cr.set_source_surface(sprite, x - sprite.get_width() // 2, ANCHOR_Y + 4 - sprite.get_height())
                self.cr.set_operator(cairo.OPERATOR_DEST_OVER)
                self.cr.paint()
            if not self.wayland:
                self.apply_shape(region, grass is not None)
                self.window.queue_draw()
        if self.wayland:
            self.redraw_overlay(region)

    def start_peck(self, now):
        self.speed = 0
        self.fed_at = now
        self.feed_target = None
        self.rest_until = now + 1.3
        self.set_idle("pause", now, 1.5)

    def advance(self, now, dt):
        if self.drag_offset is not None:
            return
        if self.feed_target is not None:
            if self.move(self.feed_target, 230, dt):
                self.start_peck(now)
            return
        if self.done_at is None and now - self.fed_at >= 2 * PECK_PERIOD and now - self.dropped_at >= SHAKE_SECONDS:
            self.done_at = now
            if self.player and not self.quiet:
                play_honk(self.player)
        if self.quiet or now < self.rest_until or self.completing(now):
            self.speed = 0
        elif self.scene == "idle":
            self.advance_idle(now, dt)
        elif self.scene in ROAM_SPEED and now >= self.roam_until:
            if self.move(self.target, ROAM_SPEED[self.scene], dt):
                self.roam_until = now + random.uniform(0.35, 1.0)
                self.target = self.activity_target()
        else:
            self.speed = 0

    def tick(self):
        now = time.monotonic()
        dt, self.last = min(0.05, now - self.last), now
        if self.pending_scene is not None and now >= self.scene_due:
            self.change_scene(self.pending_scene, now)
        self.advance(now, dt)
        self.update_pose(now, dt)
        return True


if __name__ == "__main__":
    if not Gtk.init_check()[0]:
        backend = os.environ.get("GDK_BACKEND", "X11 или Wayland")
        raise SystemExit(f"Не удалось открыть графический сеанс ({backend}).")
    display = Gdk.Display.get_default()
    layer_shell = None
    if display.__gtype__.name == "GdkWaylandDisplay":
        try:
            gi.require_version("GtkLayerShell", "0.1")
            from gi.repository import GtkLayerShell as layer_shell
        except (ImportError, ValueError):
            raise SystemExit("Для Wayland нужен GTK Layer Shell (Debian: gir1.2-gtklayershell-0.1).")
        if not layer_shell.is_supported():
            raise SystemExit("Композитор Wayland не поддерживает Layer Shell. В терминале: /goose run.")
    Goose(display, layer_shell)
    Gtk.main()
