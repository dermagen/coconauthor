"""Build docs/cococ.html from docs/book/cococ.src.html by inlining the illustrations.

    python3 docs/book/build_book.py

Placeholders in the source:
    <!--PORTRAIT:id-->   a round portrait of a cast member (see illustrations.CAST)
    <!--SCENE:name-->    a wide scene (see illustrations.SCENES), wrapped in a <figure class="ill">
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import illustrations as ill  # noqa: E402

CAPTIONS = {
    "hero": "",
    "ch1": "23:47. Farah hits send.",
    "ch5": "One chair is empty, and the committee can still decide.",
    "ch6": "Dr. Tanabe's question: why should I believe your checker?",
    "ch8": "One case, three organisations. Who handles it?",
    "ch9": "One operator apologises. The other blames the machine.",
    "epilogue": "Tom pins it up. It can't contradict itself any more.",
}


def build() -> str:
    with open(os.path.join(HERE, "cococ.src.html"), encoding="utf-8") as f:
        src = f.read()

    def portrait(m):
        return ill.portrait(m.group(1))

    def scene(m):
        name = m.group(1)
        cap = CAPTIONS.get(name, "")
        return (f'<figure class="ill ill-{name}">{ill.SCENES[name]()}'
                + (f'<figcaption class="illcap">{cap}</figcaption>' if cap else "") + "</figure>")

    out = re.sub(r"<!--PORTRAIT:(\w+)-->", portrait, src)
    out = re.sub(r"<!--SCENE:(\w+)-->", scene, out)
    left = re.findall(r"<!--(?:PORTRAIT|SCENE):\w+-->", out)
    if left:
        raise SystemExit(f"unresolved placeholders: {left}")
    return out


if __name__ == "__main__":
    dest = os.path.join(os.path.dirname(HERE), "cococ.html")
    html = build()
    with open(dest, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    print(f"wrote {dest} ({len(html) // 1024} KiB)")
