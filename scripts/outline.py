"""Turns <text> into shapes, so the images look the same everywhere, even where fonts are blocked."""
import re
from html import unescape


def outline(svg, glyphs, kern=None):
    """glyphs: {"O500": {"a": [advance, path]}, ...}, in 1000 units per em. Onest (O) and JetBrains Mono (J)."""
    used = {}

    def attribute(tag, name, default=None):
        found = re.search(rf'\b{name}="([^"]*)"', tag)
        return found[1] if found else default

    def convert(match):
        tag, inner = match[1], match[2]
        classes = (attribute(tag, "class", "")).split()
        size, spacing = float(attribute(tag, "font-size")), float(attribute(tag, "letter-spacing", 0))
        parts, x = [], 0.0
        for piece in re.finditer(r"<tspan([^>]*)>([^<]*)</tspan>|([^<]+)", inner):
            span, text = piece[1] or "", unescape(piece[2] if piece[2] is not None else piece[3])
            kinds = classes + attribute(span, "class", "").split()
            font = "J500" if "m" in kinds else "O700" if "b" in kinds else "O500"
            s = float(attribute(span, "font-size", size)) / 1000
            fill = attribute(span, "fill", attribute(tag, "fill", "#fff"))
            extra = kern(font, text) if kern else [0] * len(text)
            shapes, cursor = "", 0.0
            for char, k in zip(text, extra):
                advance, path = glyphs[font][char]
                if path:
                    name = used.setdefault((font, char), f"t{len(used)}")
                    shapes += f'<use href="#{name}" x="{cursor:.0f}"/>'
                cursor += advance + k + spacing / s
            parts.append(f'<g transform="translate({x:.1f} 0) scale({s:.5g})" fill="{fill}">{shapes}</g>')
            x += cursor * s
        shift = {"middle": x / 2, "end": x}.get(attribute(tag, "text-anchor"), 0)
        keep = "".join(f' {a}="{attribute(tag, a)}"' for a in ("style",) if attribute(tag, a))
        rest = " ".join(c for c in classes if c not in ("m", "b"))
        place = f'<g transform="translate({float(attribute(tag, "x")) - shift:.1f} {attribute(tag, "y")})">{"".join(parts)}</g>'
        return f'<g class="{rest}"{keep}>{place}</g>' if rest else place

    svg = re.sub(r"<text([^>]*)>(.*?)</text>", convert, svg, flags=re.S)
    shapes = "".join(f'<path id="{name}" d="{glyphs[font][char][1]}"/>' for (font, char), name in used.items())
    return svg.replace("</defs>", shapes + "</defs>", 1)
