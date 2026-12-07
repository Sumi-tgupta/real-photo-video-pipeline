"""Manim scene: ek spec JSON (env SCENE_SPEC) se ek scene render karta hai.
Photo hai   -> Ken Burns zoom + word-synced captions.
Photo nahi  -> kinetic text (words voice ke saath jalte hain) + ambient rings.
Timing ek hi custom Timeline animation se control hoti hai (Succession ke ghost bug se bachne ke liye).
"""
import json, os, re
from manim import *

config.background_color = "#010127"
GOLD, DIM, WHITE_, NAVY = "#F2B544", "#4A5270", "#F4F6FB", "#010127"
FONT = "Noto Sans"
SENT_END = re.compile(r"[.!?।]$")


def _core(w):
    return re.sub(r"\W", "", w)


def _ramp(t, a, b):
    """0 -> 1 as t goes a -> b."""
    return 0.0 if t <= a else 1.0 if t >= b else (t - a) / (b - a)


class Zoom(Animation):
    """Sasta Ken Burns: sirf corner points scale hote hain (pixels nahi)."""
    def __init__(self, mob, f0, f1, **kw):
        super().__init__(mob, **kw)
        self.f0, self.f1 = f0, f1

    def begin(self):
        self.p0 = self.mobject.points.copy()
        self.c = self.mobject.get_center()
        super().begin()

    def interpolate_mobject(self, alpha):
        f = self.f0 + (self.f1 - self.f0) * alpha
        self.mobject.points = self.c + (self.p0 - self.c) * f


class Timeline(Animation):
    """fn(t_seconds) har frame par call hota hai; mobject = sab kuch jo scene mein dikhna hai."""
    def __init__(self, mob, fn, **kw):
        super().__init__(mob, **kw)
        self.fn = fn

    def interpolate_mobject(self, alpha):
        self.fn(alpha * self.run_time)


class UnitScene(Scene):
    def construct(self):
        spec = json.load(open(os.environ["SCENE_SPEC"]))
        fps = spec["fps"]
        T = (spec["frames"] - 0.5) / fps  # exact frame count
        self.fw, self.fh = config.frame_width, config.frame_height
        self.portrait = self.fw < self.fh
        words = [[w.strip(), max(0.0, s), e] for w, s, e in spec["words"] if w.strip()]
        if spec.get("image"):
            self.photo_scene(spec, T, words)
        else:
            self.kinetic_scene(spec, T, words)

    # ---------- shared ----------
    def ambient(self):
        anims = []
        for r, op, ang in [(2.6, .13, PI / 3), (3.8, .09, -PI / 4), (5.2, .06, PI / 5)]:
            ring = DashedVMobject(
                Circle(radius=r, stroke_width=2, stroke_color=GOLD, stroke_opacity=op), num_dashes=48)
            self.add(ring)
            anims.append(Rotate(ring, angle=ang, about_point=ORIGIN, rate_func=linear))
        return anims

    # ---------- kinetic text ----------
    def kinetic_scene(self, spec, T, words):
        amb = self.ambient()
        if not words:
            self.play(*amb, run_time=T)
            return
        per = 18 if self.portrait else 26
        pages = [words[i:i + per] for i in range(0, len(words), per)]
        size = 38 if self.portrait else 40
        fade = 0.25
        built = []  # (vg, mobs, page, show_start, show_end, key flags)
        for pi, page in enumerate(pages):
            vg, mobs = self.layout(page, size)
            vg.set_opacity(0)
            self.add(vg)
            start = max(0.0, page[0][1] - fade)
            nxt = pages[pi + 1][0][1] - fade if pi + 1 < len(pages) else T + 1
            end = min(max(page[-1][2] + 0.4, start + 0.5), nxt)
            keys = []
            for i, (w, s, e) in enumerate(page):
                prev = page[i - 1][0] if i else ""
                core = _core(w)
                keys.append((core[:1].isupper() and not SENT_END.search(prev) and i > 0)
                            or len(core) >= 10 or any(c.isdigit() for c in core))
            built.append((vg, mobs, page, start, end, keys))
        dim_c, white_c, gold_c = ManimColor(DIM), ManimColor(WHITE_), ManimColor(GOLD)
        last = {}

        def tick(t):
            for pi, (vg, mobs, page, a, b, keys) in enumerate(built):
                if t < a - 0.01 or t > b + fade + 0.01:
                    if last.get(pi) != "off":
                        vg.set_opacity(0); last[pi] = "off"
                    continue
                op = min(_ramp(t, a, a + fade), 1 - _ramp(t, b, b + fade))
                for m, (w, s, e), k in zip(mobs, page, keys):
                    lit = _ramp(t, s, s + 0.12)
                    col = interpolate_color(dim_c, gold_c if k else white_c, lit)
                    m.set_color(col)
                    m.set_opacity(op)
                last[pi] = "on"

        self.play(Timeline(VGroup(*[x[0] for x in built]), tick, rate_func=linear), *amb, run_time=T)

    def layout(self, page, size):
        maxw = self.fw * (0.88 if self.portrait else 0.82)
        gap = 0.28 * size / 40
        mobs = [Text(w, font=FONT, font_size=size, color=DIM) for w, _, _ in page]
        rows, row, cw = [], [], 0.0
        for m in mobs:
            if row and cw + gap + m.width > maxw:
                rows.append(row); row, cw = [], 0.0
            cw += (gap if row else 0) + m.width
            row.append(m)
        rows.append(row)
        vg = VGroup(*[VGroup(*r).arrange(RIGHT, buff=gap) for r in rows]).arrange(DOWN, buff=0.4)
        vg.move_to(ORIGIN)
        return vg, mobs

    # ---------- photo + Ken Burns ----------
    def photo_scene(self, spec, T, words):
        img = ImageMobject(spec["image"])
        maxw = self.fw * 0.92
        maxh = self.fh * (0.5 if self.portrait else 0.66)
        aspect = img.width / img.height
        img.scale_to_fit_width(min(maxw, maxh * aspect))
        img.move_to(UP * (1.0 if self.portrait else 0.5))
        frame = SurroundingRectangle(img, buff=0.05, color=GOLD, stroke_width=2)
        self.add(img, frame)
        if spec.get("credit"):
            cr = Text(spec["credit"], font=FONT, font_size=14, color=DIM)
            cr.scale_to_fit_width(min(cr.width, self.fw * 0.9))
            cr.to_corner(DR, buff=0.2)
            self.add(cr)
        k = 1.10
        f0, f1 = (1.0, k) if spec.get("variant", 0) % 2 == 0 else (k, 1.0)
        anims = [Zoom(img, f0, f1, rate_func=linear), Zoom(frame, f0, f1, rate_func=linear)]
        caps = self.captions(words, T)
        if caps:
            groups, bounds = zip(*caps)
            fd = 0.12

            def tick(t):
                for g, (a, b) in zip(groups, bounds):
                    f = min(fd, (b - a) / 4)
                    o = min(_ramp(t, a, a + f), 1 - _ramp(t, b - f, b)) if a <= t <= b else 0.0
                    g[0].set_fill(opacity=0.75 * o)
                    g[1].set_opacity(o)

            for g in groups:
                g[0].set_fill(opacity=0); g[1].set_opacity(0)
                self.add(g)
            anims.append(Timeline(VGroup(*groups), tick, rate_func=linear))
        self.play(*anims, run_time=T)

    def phrases(self, words):
        out, cur = [], []
        for w in words:
            if cur and (len(cur) >= 8 or sum(len(x[0]) for x in cur) > 46
                        or SENT_END.search(cur[-1][0]) or w[1] - cur[-1][2] > 0.6):
                out.append(cur); cur = []
            cur.append(w)
        if cur:
            out.append(cur)
        return out

    def captions(self, words, T):
        ph = self.phrases(words)
        if not ph:
            return []
        b = []
        for p in ph:
            b.append(max(p[0][1], (b[-1] + 0.15) if b else 0.0))
        size = 26 if self.portrait else 30
        y = -1.6 if self.portrait else -(self.fh / 2) + 1.15
        maxw = self.fw * 0.9
        out = []
        for i, p in enumerate(ph):
            end = b[i + 1] if i + 1 < len(ph) else T
            if end - b[i] < 0.1:
                continue
            t = Text(" ".join(x[0] for x in p), font=FONT, font_size=size, color=WHITE_)
            if t.width > maxw - 0.4:
                t.scale_to_fit_width(maxw - 0.4)
            box = SurroundingRectangle(t, buff=0.16, corner_radius=0.1, stroke_width=0,
                                       fill_color=NAVY, fill_opacity=0.75)
            out.append((VGroup(box, t).move_to(UP * y), (b[i], end)))
        return out
