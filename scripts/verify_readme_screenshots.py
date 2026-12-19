"""Verify README relative links, complete evidence inventory and image layout.

This checks source structure; visual rendering must also be inspected separately.
"""
import re
import struct
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


class MediaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.images = []
        self.details_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "details":
            self.details_depth += 1
        if tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"])
        if tag == "img":
            attrs["in_details"] = self.details_depth > 0
            self.images.append(attrs)
            self.links.append(attrs.get("src", ""))

    def handle_endtag(self, tag):
        if tag == "details":
            self.details_depth = max(0, self.details_depth - 1)


def validate(root, content):
    """Return errors instead of exiting, so regressions can exercise real fixtures."""
    errors = []
    root = Path(root).resolve()
    media = MediaParser()
    media.feed(content)
    markdown_links = re.findall(r"!?\[[^\]]*\]\(([^\s)]+)\)", content)
    links = set(markdown_links + media.links)
    for link in sorted(links):
        parsed = urlsplit(link)
        if parsed.scheme or parsed.netloc or not parsed.path:
            continue
        relative = unquote(parsed.path)
        target = root
        for part in Path(relative).parts:
            if part in (".", ""):
                continue
            if part == ".." or not target.is_dir() or part not in {p.name for p in target.iterdir()}:
                errors.append(f"Missing, unsafe or case-mismatched link: {link}")
                break
            target /= part
        else:
            if not target.resolve().is_relative_to(root) or not target.exists():
                errors.append(f"Invalid local link: {link}")

    disk = {p.name for p in (root / "screenshots").glob("*.png")}
    referenced = {unquote(urlsplit(link).path).removeprefix("screenshots/")
                  for link in links if link.startswith("screenshots/")}
    if not disk:
        errors.append("No screenshot inventory found")
    for missing in sorted(disk - referenced):
        errors.append(f"Screenshot missing from evidence index: {missing}")

    if re.search(r"!\[[^\]]*\]\(", content):
        errors.append("Use independent centered HTML blocks for selected images")
    logo = "screenshots/sdnflowguard-logo.png"
    if not media.images or media.images[0].get("src") != logo:
        errors.append("Original logo must be the first image")
    if len(media.images) != len(disk) or len({a.get("src") for a in media.images}) != len(disk):
        errors.append("Embed each evidence image and the original logo exactly once")
    featured = [a for a in media.images if not a["in_details"] and a.get("src") != logo]
    expected_featured = {
        "screenshots/Hinh_4.6_Dashboard_RX_TX.png",
        "screenshots/Hinh_4.4_Topo_6Switch_9Host.png",
        "screenshots/Hinh_4.8_Anomaly_Host_Correlation.png",
        "screenshots/Hinh_4.10_DecisionLogs_93_Actions.png",
    }
    if {a.get("src") for a in featured} != expected_featured or len(featured) != 4:
        errors.append("Feature exactly Dashboard, Topology, Anomaly Detection and Decision Logs")
    blocks = re.findall(r"<p\b[^>]*>.*?</p>", content, re.DOTALL | re.IGNORECASE)
    image_blocks = [block for block in blocks if re.search(r"<img\b", block, re.IGNORECASE)]
    if len(image_blocks) != len(media.images):
        errors.append("Each image must have its own paragraph")
    for block in image_blocks:
        parsed = MediaParser()
        parsed.feed(block)
        if len(parsed.images) != 1 or not re.match(r'<p\s+align=["\x27]center["\x27]\s*>', block):
            errors.append("Image block must be independently centered with one image")
            continue
        attrs = parsed.images[0]
        is_logo = attrs.get("src") == logo
        if "height" in attrs or "style" in attrs:
            errors.append("Image must retain its natural aspect ratio without height/style")
        try:
            width = int(attrs.get("width", "0"))
            image_path = root / attrs.get("src", "")
            # Read only the PNG header; no imaging dependency or image mutation.
            with image_path.open("rb") as png:
                header = png.read(24)
            if header[:8] != b"\x89PNG\r\n\x1a\n":
                raise ValueError("Invalid PNG header")
            native_width, native_height = struct.unpack(">II", header[16:24])
            if is_logo:
                if width != 260:
                    errors.append("Logo width must be 260")
            elif native_width >= native_height:
                if not 850 <= width <= 900:
                    errors.append("Landscape image width must be 850 to 900")
            elif not 1 <= width <= min(600, native_width):
                errors.append("Portrait image must fit its natural width, at most 600")
        except (OSError, ValueError, struct.error):
            errors.append("Image must have a valid PNG and numeric width")
        if not attrs.get("alt", "").strip() or (not is_logo and not re.search(r"<em>[^<]+</em>", block)):
            errors.append("Image requires alt text and a caption")
        if not is_logo and not re.search(r'<a\s+href=["\x27]' + re.escape(attrs.get("src", "")) + r'["\x27]', block):
            errors.append("Image anchor must link to the same original file")
    if not re.search(r'<h1\s+align="center">\s*SDNFlowGuard\s*</h1>', content):
        errors.append("Keep the centered SDNFlowGuard title")
    for introduction in (
        "Automated Software-Defined Network Defense & Security Monitoring Platform",
        "Nghiên cứu và triển khai phòng thủ mạng tự động qua SDN tích hợp giám sát bằng ELK Stack.",
    ):
        if introduction not in content:
            errors.append("Required header introduction is missing")
    if content.count("```") % 2:
        errors.append("Unclosed fenced code block")
    return errors


def main():
    root = Path(__file__).resolve().parents[1]
    try:
        content = (root / "README.md").read_text(encoding="utf-8")
        errors = validate(root, content)
    except (OSError, UnicodeError) as exc:
        errors = [str(exc)]
    for error in errors:
        print(f"[FAIL] {error}")
    if errors:
        return 1
    count = len(list((root / "screenshots").glob("*.png")))
    print(f"[PASS] {count}/{count} evidence files linked; all relative links match exact case.")
    print("[PASS] Original logo, four featured screenshots and collapsed evidence: centered, captioned, natural aspect ratio.")
    print("[NOTE] Structural validation does not replace wide/narrow visual inspection.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
