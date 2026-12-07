"""Flat, contemporary 'corporate' illustrations for the Coconauthor book, as inline SVG.

Everything is drawn from simple shapes so the book stays a single, self-contained
HTML file (no remote images), prints crisply to PDF, and can be regenerated.

    person(...)   a full figure (standing, waving, holding a tablet, sitting, in a wheelchair)
    portrait(id)  a round bust portrait of a cast member
    SCENES[name]  wide scene illustrations used at the cover and in chapters
"""
from __future__ import annotations

# ------------------------------------------------------------------ palette
BLUE_D, BLUE, BLUE_L, BLUE_XL, SKY = "#1f3f73", "#2f6fb5", "#7fb3e8", "#cfe3f7", "#e8f2fc"
ORANGE, GOLD, CORAL, PEACH = "#f08a3c", "#f2b134", "#e76f51", "#ffd9b8"
TEAL, GREEN, GREEN_D = "#2a9d8f", "#57b894", "#2e7d5b"
CREAM, WOOD, INK, WHITE = "#fff4e6", "#e9c99f", "#22263a", "#ffffff"

SKIN = {"s1": "#f6d2b8", "s2": "#eab98f", "s3": "#d39a6a", "s4": "#a8693f", "s5": "#7a4a2a", "s6": "#5a3520"}

# ------------------------------------------------------------------ the cast
CAST = {
    "amara":  dict(name="Amara Okonkwo", skin="s5", hair="coily", hair_c="#1b1412", top=ORANGE, top2=WHITE,
                   bottom=BLUE_D, shoes=INK, pose="tablet", earrings=GOLD),
    "lin":    dict(name="Lin Wei", skin="s2", hair="bob", hair_c="#1d1a1f", top=TEAL, top2="#e8f5f3",
                   bottom=INK, shoes=INK, pose="sit", glasses=True),
    "farah":  dict(name="Farah Haddad", skin="s3", hair="long", hair_c="#2b1b14", top=CORAL, top2=CREAM,
                   bottom=BLUE_D, shoes=INK, pose="wheel"),
    "mateo":  dict(name="Mateo Rivas", skin="s3", hair="curly", hair_c="#2a1a12", top=GOLD, top2=WHITE,
                   bottom=BLUE, shoes=CORAL, pose="stand", hoodie=True),
    "yuki":   dict(name="Dr. Yuki Tanabe", skin="s1", hair="bun", hair_c="#b9b6b2", top="#7b4fa1", top2=WHITE,
                   bottom=INK, shoes=INK, pose="wave", glasses=True, skirt=True),
    "sipho":  dict(name="Sipho Ndlovu", skin="s6", hair="crop", hair_c="#141010", top=BLUE, top2=WHITE,
                   bottom=INK, shoes=WHITE, pose="stand", beard=True, captions=True),
    "grace":  dict(name="Grace Mensah-Larsen", skin="s4", hair="locs", hair_c="#1a1210", top=BLUE_D, top2=GOLD,
                   bottom=BLUE_D, shoes=CORAL, pose="tablet", skirt=True),
    "tom":    dict(name="Tom Brennan", skin="s1", hair="bald", hair_c="#d9d6d0", top="#8a5a44", top2=CREAM,
                   bottom="#5b6475", shoes=INK, pose="stand", beard=True, glasses=True, cardigan=True),
    "arjun":  dict(name="Arjun Mehta", skin="s4", hair="quiff", hair_c="#15110f", top=GREEN, top2=WHITE,
                   bottom=BLUE, shoes=WHITE, pose="wave", hoodie=True),
    "dale":   dict(name="Dale Hutchins", skin="s1", hair="side", hair_c="#b8742a", top="#5a6e8c", top2=WHITE,
                   bottom=INK, shoes="#6b3f22", pose="stand", tie=CORAL),
}


def _g(inner: str, x=0.0, y=0.0, s=1.0, extra="") -> str:
    return f'<g transform="translate({x:.1f},{y:.1f}) scale({s:.3f})"{extra}>{inner}</g>'


# ------------------------------------------------------------------ heads and hair
def _hair_back(p) -> str:
    c, h = p["hair_c"], p["hair"]
    if h == "long":
        return f'<path d="M-27,-296 Q-30,-328 0,-327 Q30,-328 27,-296 L31,-236 Q0,-228 -31,-236 Z" fill="{c}"/>'
    if h == "coily":
        return f'<circle cx="0" cy="-300" r="36" fill="{c}"/>'
    if h == "locs":
        locs = "".join(f'<rect x="{x}" y="-300" width="9" height="{62 + (i % 3) * 8}" rx="4.5" fill="{c}"/>'
                       for i, x in enumerate(range(-33, 30, 8)))
        return locs
    if h == "bob":
        return f'<path d="M-28,-294 Q-30,-328 0,-327 Q30,-328 28,-294 L29,-268 Q0,-262 -29,-268 Z" fill="{c}"/>'
    return ""


def _hair_front(p) -> str:
    c, h = p["hair_c"], p["hair"]
    cap = f'<path d="M-25,-292 Q-27,-323 0,-323 Q27,-323 25,-292 Q16,-307 0,-306 Q-16,-307 -25,-292 Z" fill="{c}"/>'
    if h in ("crop",):
        return f'<path d="M-24,-296 Q-24,-320 0,-320 Q24,-320 24,-296 Q12,-306 0,-305 Q-12,-306 -24,-296 Z" fill="{c}"/>'
    if h == "short" or h == "side":
        swoop = f'<path d="M-25,-296 Q-24,-326 6,-324 Q28,-320 25,-294 Q14,-312 -4,-308 Q-16,-305 -25,-296 Z" fill="{c}"/>'
        return swoop
    if h == "quiff":
        return (f'<path d="M-24,-292 Q-26,-322 -2,-330 Q20,-334 26,-312 Q27,-300 24,-292 Q14,-310 0,-308 '
                f'Q-14,-306 -24,-292 Z" fill="{c}"/>')
    if h == "curly":
        return "".join(f'<circle cx="{x}" cy="{y}" r="9" fill="{c}"/>'
                       for x, y in ((-20, -306), (-10, -317), (2, -320), (14, -316), (22, -305), (-24, -294), (25, -294)))
    if h == "bun":
        return cap + f'<circle cx="0" cy="-326" r="11" fill="{c}"/>'
    if h == "bald":
        return (f'<path d="M-25,-296 Q-25,-286 -22,-282 L-20,-296 Z" fill="{c}"/>'
                f'<path d="M25,-296 Q25,-286 22,-282 L20,-296 Z" fill="{c}"/>')
    if h in ("long", "bob"):
        return f'<path d="M-25,-293 Q-24,-322 2,-322 Q26,-320 25,-290 Q10,-310 -6,-306 Q-18,-302 -25,-293 Z" fill="{c}"/>'
    if h == "coily":
        return ""
    if h == "locs":
        return f'<path d="M-26,-294 Q-26,-326 0,-326 Q26,-326 26,-294 Q14,-310 0,-309 Q-14,-310 -26,-294 Z" fill="{c}"/>'
    return cap


def _head(p) -> str:
    skin = SKIN[p["skin"]]
    out = [_hair_back(p),
           f'<rect x="-8" y="-274" width="16" height="24" rx="5" fill="{skin}"/>',
           f'<circle cx="-24" cy="-291" r="5" fill="{skin}"/><circle cx="24" cy="-291" r="5" fill="{skin}"/>',
           f'<circle cx="0" cy="-292" r="24" fill="{skin}"/>']
    if p.get("beard"):
        out.append(f'<path d="M-22,-292 Q-21,-264 0,-262 Q21,-264 22,-292 Q12,-276 0,-277 Q-12,-276 -22,-292 Z" '
                   f'fill="{p["hair_c"]}"/>')
    # face: friendly dots and a smile
    out.append(f'<circle cx="-8" cy="-293" r="2.4" fill="{INK}"/><circle cx="8" cy="-293" r="2.4" fill="{INK}"/>')
    out.append(f'<path d="M-7,-283 Q0,-276 7,-283" stroke="{INK}" stroke-width="2.2" fill="none" stroke-linecap="round"/>')
    out.append('<circle cx="-13" cy="-284" r="3.2" fill="#f19a8a" opacity=".35"/>'
               '<circle cx="13" cy="-284" r="3.2" fill="#f19a8a" opacity=".35"/>')
    if p.get("glasses"):
        out.append(f'<g stroke="{INK}" stroke-width="2" fill="{WHITE}" fill-opacity=".25">'
                   f'<circle cx="-9" cy="-293" r="6.5"/><circle cx="9" cy="-293" r="6.5"/>'
                   f'<path d="M-2.5,-293 L2.5,-293" fill="none"/></g>')
    if p.get("earrings"):
        out.append(f'<circle cx="-25" cy="-283" r="3" fill="{p["earrings"]}"/><circle cx="25" cy="-283" r="3" fill="{p["earrings"]}"/>')
    out.append(_hair_front(p))
    return "".join(out)


# ------------------------------------------------------------------ bodies
def _upper(p, dy=0.0, arms="down") -> str:
    """Torso, arms and head; dy shifts it down (for sitting)."""
    skin, top, top2 = SKIN[p["skin"]], p["top"], p["top2"]
    t = [f'<g transform="translate(0,{dy})">']
    # arms behind/at the side
    if arms in ("down", "tablet", "wave", "lap"):
        t.append(f'<rect x="-56" y="-246" width="17" height="98" rx="8.5" fill="{top}"/>'
                 f'<circle cx="-47.5" cy="-146" r="8" fill="{skin}"/>')
    if arms == "down":
        t.append(f'<rect x="39" y="-246" width="17" height="98" rx="8.5" fill="{top}"/>'
                 f'<circle cx="47.5" cy="-146" r="8" fill="{skin}"/>')
    elif arms == "lap":
        t.append(f'<rect x="39" y="-246" width="17" height="80" rx="8.5" fill="{top}"/>'
                 f'<circle cx="40" cy="-166" r="8" fill="{skin}"/>')
    elif arms == "wave":
        t.append(f'<g transform="rotate(-150,47,-238)"><rect x="39" y="-246" width="17" height="92" rx="8.5" fill="{top}"/>'
                 f'<circle cx="47.5" cy="-152" r="8.5" fill="{skin}"/></g>')
    # torso
    t.append(f'<path d="M-44,-250 Q-48,-170 -38,-140 L38,-140 Q48,-170 44,-250 Q0,-264 -44,-250 Z" fill="{top}"/>')
    if p.get("hoodie"):
        t.append(f'<path d="M-18,-256 Q0,-236 18,-256" stroke="{top2}" stroke-width="4" fill="none"/>'
                 f'<rect x="-20" y="-182" width="40" height="22" rx="8" fill="#000" opacity=".08"/>')
    else:
        t.append(f'<path d="M-13,-254 L0,-222 L13,-254 Z" fill="{top2}"/>')
        if p.get("cardigan"):
            t.append(f'<path d="M0,-222 L0,-142" stroke="#000" stroke-opacity=".12" stroke-width="3"/>'
                     f'<circle cx="0" cy="-200" r="2" fill="{CREAM}"/><circle cx="0" cy="-178" r="2" fill="{CREAM}"/>')
        else:
            t.append(f'<path d="M-13,-254 L-4,-200 L-20,-160" stroke="#000" stroke-opacity=".10" stroke-width="3" fill="none"/>'
                     f'<path d="M13,-254 L4,-200 L20,-160" stroke="#000" stroke-opacity=".10" stroke-width="3" fill="none"/>')
    if p.get("tie"):
        t.append(f'<path d="M-4,-244 L4,-244 L6,-196 L0,-188 L-6,-196 Z" fill="{p["tie"]}"/>')
    if arms == "tablet":
        t.append(f'<g transform="rotate(-8,20,-190)"><rect x="-8" y="-214" width="52" height="38" rx="5" fill="{WHITE}" '
                 f'stroke="{BLUE_L}" stroke-width="3"/><rect x="0" y="-206" width="22" height="4" rx="2" fill="{BLUE_L}"/>'
                 f'<rect x="0" y="-198" width="34" height="4" rx="2" fill="{BLUE_XL}"/></g>'
                 f'<rect x="10" y="-236" width="17" height="62" rx="8.5" fill="{top}" transform="rotate(-38,18,-236)"/>'
                 f'<circle cx="44" cy="-190" r="8" fill="{skin}"/>')
    t.append(_head(p))
    t.append("</g>")
    return "".join(t)


def _legs_standing(p) -> str:
    skin, bottom, shoes = SKIN[p["skin"]], p["bottom"], p["shoes"]
    if p.get("skirt"):
        return (f'<rect x="-22" y="-100" width="13" height="96" rx="6" fill="{skin}"/>'
                f'<rect x="9" y="-100" width="13" height="96" rx="6" fill="{skin}"/>'
                f'<path d="M-40,-150 L40,-150 L48,-84 Q0,-76 -48,-84 Z" fill="{bottom}"/>'
                f'<ellipse cx="-17" cy="-4" rx="14" ry="6" fill="{shoes}"/><ellipse cx="17" cy="-4" rx="14" ry="6" fill="{shoes}"/>')
    return (f'<rect x="-30" y="-152" width="27" height="148" rx="10" fill="{bottom}"/>'
            f'<rect x="3" y="-152" width="27" height="148" rx="10" fill="{bottom}"/>'
            f'<ellipse cx="-18" cy="-4" rx="17" ry="7" fill="{shoes}"/><ellipse cx="18" cy="-4" rx="17" ry="7" fill="{shoes}"/>')


def _chair(color=BLUE) -> str:
    return (f'<rect x="-46" y="-150" width="14" height="66" rx="7" fill="{BLUE_D}"/>'
            f'<rect x="-46" y="-96" width="104" height="14" rx="7" fill="{color}"/>'
            f'<rect x="2" y="-84" width="8" height="58" fill="{BLUE_D}"/>'
            f'<path d="M-28,-26 L40,-26" stroke="{BLUE_D}" stroke-width="8" stroke-linecap="round"/>'
            f'<circle cx="-28" cy="-16" r="7" fill="{INK}"/><circle cx="40" cy="-16" r="7" fill="{INK}"/>')


def _legs_sitting(p) -> str:
    bottom, shoes, skin = p["bottom"], p["shoes"], SKIN[p["skin"]]
    shin = skin if p.get("skirt") else bottom
    return (f'<rect x="-34" y="-114" width="96" height="27" rx="12" fill="{bottom}"/>'
            f'<rect x="42" y="-104" width="22" height="98" rx="10" fill="{shin}"/>'
            f'<ellipse cx="60" cy="-5" rx="17" ry="7" fill="{shoes}"/>')


def _wheelchair() -> str:
    return (f'<circle cx="-6" cy="-62" r="56" fill="none" stroke="{INK}" stroke-width="9"/>'
            f'<circle cx="-6" cy="-62" r="44" fill="none" stroke="{BLUE_L}" stroke-width="3"/>'
            f'<circle cx="-6" cy="-62" r="6" fill="{INK}"/>'
            f'<path d="M-50,-160 L-50,-96 L58,-96 L70,-10" stroke="{BLUE_D}" stroke-width="8" fill="none" '
            f'stroke-linecap="round" stroke-linejoin="round"/>'
            f'<circle cx="70" cy="-10" r="10" fill="{INK}"/>')


def person(pid: str, x: float, y: float, s: float = 1.0, pose: str | None = None) -> str:
    p = CAST[pid]
    pose = pose or p["pose"]
    if pose in ("sit", "wheel"):
        body = (_wheelchair() if pose == "wheel" else _chair()) + _legs_sitting(p) + _upper(p, dy=52, arms="lap")
        if pose == "wheel":   # wheel rim in front of the legs, like a real side view
            body += f'<circle cx="-6" cy="-62" r="56" fill="none" stroke="{INK}" stroke-width="9" opacity=".9"/>'
    else:
        arms = {"stand": "down", "wave": "wave", "tablet": "tablet"}[pose]
        body = _legs_standing(p) + _upper(p, arms=arms)
    shadow = '<ellipse cx="8" cy="0" rx="62" ry="9" fill="#1f3f73" opacity=".10"/>'
    return _g(shadow + body, x, y, s)


def portrait(pid: str, size: int = 96) -> str:
    """Round bust portrait for the cast cards."""
    p = CAST[pid]
    bg = {"amara": PEACH, "lin": "#d7f0ec", "farah": "#ffe1d6", "mateo": "#fff0c7", "yuki": "#eadcf5",
          "sipho": BLUE_XL, "grace": "#e3e9f6", "tom": "#f3e3d6", "arjun": "#dcf3e6", "dale": "#e6ebf2"}[pid]
    body = _upper(p, arms="down")
    extra = ""
    if p.get("captions"):
        extra = (f'<g transform="translate(52,-326)"><rect x="-22" y="-14" width="44" height="26" rx="8" fill="{WHITE}" '
                 f'stroke="{BLUE}" stroke-width="2.5"/><text x="0" y="5" font-family="Segoe UI,Arial,sans-serif" '
                 f'font-weight="800" font-size="14" text-anchor="middle" fill="{BLUE}">CC</text></g>')
    behind = ""
    if p["pose"] == "wheel":   # the wheelchair's push handles behind the shoulders
        behind = (f'<path d="M-58,-190 L-58,-262 Q-58,-272 -68,-272" stroke="{BLUE_D}" stroke-width="8" fill="none" '
                  f'stroke-linecap="round"/><path d="M58,-190 L58,-262 Q58,-272 68,-272" stroke="{BLUE_D}" '
                  f'stroke-width="8" fill="none" stroke-linecap="round"/>')
    inner = (f'<clipPath id="pc-{pid}"><circle cx="0" cy="-268" r="78"/></clipPath>'
             f'<circle cx="0" cy="-268" r="78" fill="{bg}"/>'
             f'<g clip-path="url(#pc-{pid})">{behind}{body}</g>{extra}')
    return (f'<svg class="portrait" viewBox="-79 -347 158 158" width="{size}" height="{size}" role="img" '
            f'aria-label="Illustration of {p["name"]}">{inner}</svg>')


# ------------------------------------------------------------------ scene furniture
def _office_bg(w: int, h: int, night=False) -> str:
    wall = "#1b2a4a" if night else SKY
    glass = "#24375f" if night else BLUE_XL
    city = "#30497a" if night else BLUE_L
    out = [f'<rect width="{w}" height="{h}" fill="{wall}"/>',
           f'<rect x="{w*0.12:.0f}" y="40" width="{w*0.76:.0f}" height="{h*0.58:.0f}" rx="10" fill="{glass}"/>']
    # skyline
    import random
    rnd = random.Random(7)
    x = w * 0.12 + 10
    while x < w * 0.88 - 30:
        bw = rnd.randint(34, 70)
        bh = rnd.randint(int(h * 0.18), int(h * 0.48))
        out.append(f'<rect x="{x:.0f}" y="{40 + h*0.58 - bh:.0f}" width="{bw}" height="{bh}" fill="{city}" opacity=".85"/>')
        for wy in range(int(40 + h * 0.58 - bh + 12), int(40 + h * 0.58 - 10), 16):
            if rnd.random() < .55:
                out.append(f'<rect x="{x + 8:.0f}" y="{wy}" width="{bw - 16}" height="5" rx="2" '
                           f'fill="{GOLD if night else WHITE}" opacity="{.75 if night else .45}"/>')
        x += bw + rnd.randint(6, 16)
    # window mullions and light beams
    for i in range(1, 4):
        mx = w * 0.12 + w * 0.76 * i / 4
        out.append(f'<rect x="{mx - 4:.0f}" y="40" width="8" height="{h*0.58:.0f}" fill="{BLUE_D}" opacity=".55"/>')
    if not night:
        out.append(f'<path d="M{w*0.3:.0f},40 L{w*0.42:.0f},40 L{w*0.22:.0f},{40+h*0.58:.0f} L{w*0.12:.0f},{40+h*0.58:.0f} Z" '
                   f'fill="{WHITE}" opacity=".22"/>')
    # floor
    out.append(f'<rect y="{h*0.70:.0f}" width="{w}" height="{h*0.30:.0f}" fill="{"#203154" if night else "#dbe9f7"}"/>')
    out.append(f'<ellipse cx="{w/2:.0f}" cy="{h*0.93:.0f}" rx="{w*0.42:.0f}" ry="{h*0.06:.0f}" fill="{BLUE_L}" opacity=".35"/>')
    return "".join(out)


def _lamp(x, y=0, glow=True) -> str:
    return (f'<rect x="{x - 1.5}" y="{y}" width="3" height="40" fill="{BLUE_D}"/>'
            f'<path d="M{x - 46},{y + 70} Q{x},{y + 22} {x + 46},{y + 70} Z" fill="{BLUE_D}"/>'
            f'<ellipse cx="{x}" cy="{y + 70}" rx="46" ry="8" fill="{GOLD}"/>'
            + (f'<path d="M{x - 40},{y + 74} L{x - 90},{y + 230} L{x + 90},{y + 230} L{x + 40},{y + 74} Z" '
               f'fill="{GOLD}" opacity=".10"/>' if glow else ""))


def _plant(x, y, s=1.0, pot=ORANGE) -> str:
    leaves = "".join(
        f'<path d="M0,-40 Q{dx * .6},{-40 - ln * .6} {dx},{-40 - ln} Q{dx * .2},{-40 - ln * .5} 0,-40 Z" fill="{c}"/>'
        for dx, ln, c in ((-42, 70, GREEN_D), (40, 76, TEAL), (-14, 96, GREEN), (18, 88, GREEN_D), (-30, 52, TEAL)))
    return _g(leaves + f'<path d="M-26,-44 L26,-44 L20,0 L-20,0 Z" fill="{pot}"/>'
                       f'<rect x="-28" y="-48" width="56" height="9" rx="3" fill="{CORAL}"/>', x, y, s)


def _clock(x, y, r=26) -> str:
    return (f'<circle cx="{x}" cy="{y}" r="{r}" fill="{WHITE}" stroke="{BLUE}" stroke-width="5"/>'
            f'<path d="M{x},{y} L{x},{y - r * .6} M{x},{y} L{x + r * .45},{y + r * .15}" stroke="{INK}" '
            f'stroke-width="3" stroke-linecap="round"/>')


def _desk(x, y, w=260, laptop=True) -> str:
    out = (f'<rect x="{x}" y="{y}" width="{w}" height="14" rx="5" fill="{WOOD}"/>'
           f'<rect x="{x + 14}" y="{y + 14}" width="10" height="{110}" fill="{BLUE_D}"/>'
           f'<rect x="{x + w - 24}" y="{y + 14}" width="10" height="{110}" fill="{BLUE_D}"/>')
    if laptop:
        out += (f'<path d="M{x + w * .35},{y} L{x + w * .38},{y - 58} L{x + w * .72},{y - 58} L{x + w * .75},{y} Z" fill="{BLUE_D}"/>'
                f'<circle cx="{x + w * .55}" cy="{y - 30}" r="6" fill="{BLUE_XL}"/>')
    return out


def _speech(x, y, text, w=None, fill=WHITE, color=INK, size=15) -> str:
    w = w or (len(text) * size * .58 + 26)
    return (f'<g transform="translate({x},{y})"><rect x="0" y="0" width="{w:.0f}" height="{size + 20}" rx="12" '
            f'fill="{fill}" stroke="{BLUE_L}" stroke-width="2"/><path d="M18,{size + 19} L12,{size + 32} L32,{size + 19} Z" '
            f'fill="{fill}"/><text x="{w / 2:.0f}" y="{size + 6}" font-family="Segoe UI,Arial,sans-serif" font-size="{size}" '
            f'font-weight="700" text-anchor="middle" fill="{color}">{text}</text></g>')


def _svg(w, h, inner, label, cls="scene") -> str:
    return (f'<svg class="{cls}" viewBox="0 0 {w} {h}" role="img" aria-label="{label}" '
            f'preserveAspectRatio="xMidYMid meet">{inner}</svg>')


# ------------------------------------------------------------------ scenes
def scene_hero() -> str:
    W, H = 1200, 600
    bg = _office_bg(W, H)
    furn = (_lamp(330) + _lamp(600) + _lamp(870) + _clock(1110, 70)
            + f'<rect x="40" y="110" width="130" height="10" rx="3" fill="{BLUE_D}"/>'
            + f'<rect x="56" y="62" width="54" height="48" rx="4" fill="{ORANGE}"/><rect x="118" y="80" width="40" height="30" rx="3" fill="{CORAL}"/>'
            + f'<rect x="1040" y="150" width="130" height="200" rx="6" fill="{WHITE}" opacity=".85"/>'
            + "".join(f'<rect x="{1052 + i * 22}" y="170" width="16" height="70" rx="3" fill="{c}"/>'
                      for i, c in enumerate((BLUE, CORAL, GOLD, TEAL, BLUE_D)))
            + "".join(f'<rect x="{1052 + i * 22}" y="256" width="16" height="70" rx="3" fill="{c}"/>'
                      for i, c in enumerate((GOLD, BLUE_D, ORANGE, BLUE, CORAL)))
            + _desk(440, 420, 330))
    floor_y = 560
    people = (person("tom", 95, floor_y, .78) + person("grace", 205, floor_y, .8, "tablet")
              + person("mateo", 305, floor_y, .8) + person("lin", 470, floor_y, .8, "sit")
              + person("farah", 640, floor_y, .8, "wheel") + person("amara", 790, floor_y, .82, "tablet")
              + person("yuki", 900, floor_y, .78, "wave") + person("sipho", 1000, floor_y, .82)
              + person("arjun", 1105, floor_y, .78, "wave"))
    extras = (_plant(40, 590, .9) + _plant(1170, 590, .8, CORAL)
              + _speech(960, 250, "CC  captions on", size=13)
              + _robot(1160, 560, .45))
    return _svg(W, H, bg + furn + people + extras, "The cast of the book in a bright open-plan office")


def _robot(x, y, s=1.0) -> str:
    inner = (f'<rect x="-34" y="-150" width="68" height="56" rx="16" fill="{WHITE}" stroke="{BLUE}" stroke-width="5"/>'
             f'<rect x="-24" y="-138" width="48" height="30" rx="9" fill="{BLUE_D}"/>'
             f'<circle cx="-10" cy="-123" r="5" fill="{GOLD}"/><circle cx="10" cy="-123" r="5" fill="{GOLD}"/>'
             f'<path d="M0,-150 L0,-170" stroke="{BLUE}" stroke-width="4"/><circle cx="0" cy="-174" r="6" fill="{CORAL}"/>'
             f'<rect x="-28" y="-90" width="56" height="62" rx="14" fill="{BLUE_XL}" stroke="{BLUE}" stroke-width="4"/>'
             f'<text x="0" y="-52" font-family="Segoe UI,Arial,sans-serif" font-size="15" font-weight="800" '
             f'text-anchor="middle" fill="{BLUE_D}">P-7</text>'
             f'<circle cx="-16" cy="-16" r="12" fill="{INK}"/><circle cx="16" cy="-16" r="12" fill="{INK}"/>')
    return _g(inner, x, y, s)


def scene_night_report() -> str:
    W, H = 1000, 420
    bg = _office_bg(W, H, night=True)
    moon = f'<circle cx="790" cy="100" r="34" fill="#fff3c4"/><circle cx="805" cy="90" r="30" fill="#24375f"/>'
    desk = _desk(330, 290, 340)
    lamp = (f'<path d="M640,290 L640,210 L600,180" stroke="{GOLD}" stroke-width="6" fill="none"/>'
            f'<path d="M580,170 L620,160 L612,195 Z" fill="{GOLD}"/>'
            f'<path d="M596,190 L540,290 L660,290 Z" fill="#ffd27a" opacity=".22"/>')
    env = ''.join(
        f'<g transform="translate({x},{y}) rotate({r})" opacity="{o}"><rect x="-22" y="-15" width="44" height="30" rx="4" '
        f'fill="{WHITE}"/><path d="M-22,-15 L0,4 L22,-15" stroke="{CORAL}" stroke-width="3" fill="none"/></g>'
        for x, y, r, o in ((700, 220, -12, 1), (760, 170, -18, .7), (820, 128, -24, .4)))
    clock = f'<text x="190" y="120" font-family="Segoe UI,Arial,sans-serif" font-weight="800" font-size="40" fill="{GOLD}">23:47</text>'
    farah = person("farah", 380, 400, .82, "wheel")
    return _svg(W, H, bg + moon + desk + lamp + farah + env + clock,
                "Farah, in her wheelchair at a desk late at night, sends her report")


def scene_committee() -> str:
    W, H = 1000, 430
    bg = _office_bg(W, H)
    table = (f'<ellipse cx="500" cy="330" rx="330" ry="40" fill="{WOOD}"/>'
             f'<rect x="490" y="330" width="20" height="80" fill="{BLUE_D}"/>')
    seated = (person("lin", 270, 400, .62, "sit") + person("sipho", 395, 405, .6, "stand")
              + person("grace", 610, 405, .6, "tablet") + person("amara", 730, 405, .6))
    # the recused member's empty chair: a tall, highlighted chair back rising above the table
    empty_chair = (f'<rect x="478" y="222" width="64" height="112" rx="18" fill="{WHITE}" stroke="{CORAL}" '
                   f'stroke-width="4" stroke-dasharray="10 7"/>'
                   f'<rect x="492" y="238" width="36" height="8" rx="4" fill="{PEACH}"/>'
                   + _speech(462, 168, "recused", size=13, fill="#fff7ea", color=CORAL))
    tags = _speech(150, 60, "quorum 3 of 4  ✓", size=15, color=GREEN_D)
    return _svg(W, H, bg + _lamp(500, 0) + seated + empty_chair + table + tags + _plant(930, 420, .8),
                "A committee meeting with one empty chair for a recused member; quorum is still reached")


def scene_lean() -> str:
    W, H = 1000, 430
    bg = _office_bg(W, H)
    board = (f'<rect x="300" y="70" width="560" height="250" rx="14" fill="#25324d" stroke="{WOOD}" stroke-width="10"/>'
             f'<text x="330" y="125" font-family="Cascadia Code,Consolas,monospace" font-size="22" fill="#e7e2ff">'
             f'theorem I3_monotone :</text>'
             f'<text x="350" y="162" font-family="Cascadia Code,Consolas,monospace" font-size="20" fill="#cfc6ff">'
             f'∀ s₁ s₂, s₁ ≤ s₂ → … →</text>'
             f'<text x="350" y="198" font-family="Cascadia Code,Consolas,monospace" font-size="20" fill="#cfc6ff">'
             f'rank s₁ ≤ rank s₂ := by decide</text>'
             f'<rect x="330" y="232" width="190" height="56" rx="12" fill="#7b4fa1"/>'
             f'<text x="425" y="268" font-family="Segoe UI,Arial,sans-serif" font-size="22" font-weight="800" '
             f'text-anchor="middle" fill="{WHITE}">Lean 4  ✓</text>'
             f'<text x="560" y="268" font-family="Segoe UI,Arial,sans-serif" font-size="18" fill="{GOLD}">0 axioms</text>')
    return _svg(W, H, bg + board + person("yuki", 220, 410, .66, "wave") + _plant(940, 420, .8),
                "Dr. Yuki Tanabe presents a Lean theorem on a blackboard")


def scene_federation() -> str:
    W, H = 1000, 430
    sky = f'<rect width="{W}" height="{H}" fill="{SKY}"/><rect y="330" width="{W}" height="100" fill="#dbe9f7"/>'

    def building(x, w, h, color, label):
        win = "".join(f'<rect x="{x + 16 + c * 30}" y="{330 - h + 24 + r * 30}" width="18" height="16" rx="3" fill="{WHITE}" opacity=".7"/>'
                      for r in range((h - 50) // 30) for c in range((w - 24) // 30))
        return (f'<rect x="{x}" y="{330 - h}" width="{w}" height="{h}" rx="8" fill="{color}"/>{win}'
                f'<text x="{x + w / 2}" y="{360}" font-family="Segoe UI,Arial,sans-serif" font-size="17" font-weight="800" '
                f'text-anchor="middle" fill="{INK}">{label}</text>')
    arrow = lambda x1, x2, y: (f'<path d="M{x1},{y} C{(x1 + x2) / 2},{y - 70} {(x1 + x2) / 2},{y - 70} {x2},{y}" '
                               f'stroke="{ORANGE}" stroke-width="6" fill="none" stroke-dasharray="2 12" stroke-linecap="round"/>'
                               f'<circle cx="{x2}" cy="{y}" r="9" fill="{ORANGE}"/>')
    inner = (sky + building(90, 170, 150, TEAL, "Project") + building(400, 210, 230, BLUE, "Foundation")
             + building(740, 200, 290, BLUE_D, "Umbrella")
             + arrow(230, 450, 150) + arrow(580, 790, 90)
             + _speech(270, 230, "who handles it?", size=14)
             + person("grace", 340, 420, .5, "tablet"))
    return _svg(W, H, inner, "Three buildings: a project, its foundation and an umbrella organisation, linked by arrows")


def scene_agents() -> str:
    W, H = 1000, 430
    bg = _office_bg(W, H)
    issues = "".join(
        f'<g transform="translate({x},{y}) rotate({r})"><rect x="0" y="0" width="92" height="34" rx="7" fill="{WHITE}" '
        f'stroke="{CORAL}" stroke-width="2.5"/><circle cx="16" cy="17" r="6" fill="{CORAL}"/>'
        f'<rect x="28" y="12" width="52" height="5" rx="2" fill="{BLUE_XL}"/><rect x="28" y="21" width="36" height="5" rx="2" '
        f'fill="{BLUE_XL}"/></g>'
        for x, y, r in ((640, 120, -8), (700, 160, 6), (760, 110, -3), (810, 175, 9), (690, 220, -5), (860, 130, 4),
                        (750, 250, 7), (840, 230, -9), (620, 270, 3)))
    inner = (bg + person("arjun", 200, 410, .64, "wave") + _robot(320, 410, .62)
             + _speech(120, 80, "sorry, my agent got it wrong", size=14)
             + issues + person("dale", 560, 410, .64) + _speech(500, 54, "340 issues?!", size=15, color=CORAL)
             + _plant(950, 420, .8))
    return _svg(W, H, inner, "Arjun with his apologetic AI agent, and Dale facing a flood of automated issues")


def scene_epilogue() -> str:
    W, H = 1000, 400
    bg = _office_bg(W, H)
    board = (f'<rect x="420" y="80" width="300" height="220" rx="10" fill="{WOOD}"/>'
             f'<rect x="470" y="100" width="200" height="180" rx="4" fill="{WHITE}"/>'
             + "".join(f'<rect x="490" y="{126 + i * 20}" width="{150 - (i % 3) * 30}" height="7" rx="3" fill="{BLUE_XL}"/>'
                       for i in range(7))
             + f'<text x="570" y="122" font-family="Segoe UI,Arial,sans-serif" font-size="14" font-weight="800" '
               f'text-anchor="middle" fill="{BLUE_D}">CODE OF CONDUCT</text>'
             + f'<circle cx="570" cy="104" r="7" fill="{CORAL}"/>')
    return _svg(W, H, bg + board + person("tom", 330, 390, .66, "wave") + person("farah", 820, 390, .62, "wheel")
                + _plant(950, 395, .7), "Tom pins the generated code of conduct to a board while Farah looks on")


SCENES = {
    "hero": scene_hero, "ch1": scene_night_report, "ch5": scene_committee, "ch6": scene_lean,
    "ch8": scene_federation, "ch9": scene_agents, "epilogue": scene_epilogue,
}
