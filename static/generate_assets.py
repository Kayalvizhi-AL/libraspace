"""Generate clean local SVG book cover art and UI illustrations for LibraSpace."""

import os

COVERS_DIR = os.path.join(os.path.dirname(__file__), "..", "static", "images", "covers")
IMAGES_DIR = os.path.join(os.path.dirname(__file__), "..", "static", "images")

COVERS = [
    ("clean-code.svg", "Clean Code", "Robert C. Martin", "#0F172A", "#3B82F6", "SOFTWARE"),
    ("python-programming.svg", "Python Programming", "Guido van Rossum", "#1E293B", "#FACC15", "PYTHON 3"),
    ("the-alchemist.svg", "The Alchemist", "Paulo Coelho", "#B45309", "#F59E0B", "FICTION"),
    ("atomic-habits.svg", "Atomic Habits", "James Clear", "#1E3A8A", "#38BDF8", "HABITS"),
    ("intro-algorithms.svg", "Intro to Algorithms", "T. H. Cormen", "#312E81", "#818CF8", "MIT PRESS"),
    ("sapiens.svg", "Sapiens", "Yuval Noah Harari", "#7C2D12", "#FB923C", "HISTORY"),
    ("brief-history-time.svg", "A Brief History of Time", "Stephen Hawking", "#090D16", "#A855F7", "COSMOS"),
    ("pragmatic-programmer.svg", "Pragmatic Programmer", "Thomas & Hunt", "#064E3B", "#34D399", "MASTERY"),
    ("deep-work.svg", "Deep Work", "Cal Newport", "#1E1B4B", "#6366F1", "FOCUS"),
    ("1984.svg", "1984", "George Orwell", "#450A0A", "#EF4444", "CLASSIC"),
    ("default-cover.svg", "LibraSpace Edition", "Library Collection", "#1D2238", "#5B4CE2", "BOOK"),
]


def _make_cover_svg(title: str, author: str, bg: str, accent: str, badge: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 420" width="300" height="420">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{bg}"/>
      <stop offset="100%" stop-color="#0B0F1E"/>
    </linearGradient>
  </defs>
  <rect width="300" height="420" rx="14" fill="url(#g)"/>
  <rect x="0" y="0" width="16" height="420" fill="{accent}" opacity="0.9"/>
  <circle cx="240" cy="95" r="78" fill="{accent}" opacity="0.14"/>
  <circle cx="95" cy="340" r="95" fill="{accent}" opacity="0.10"/>
  <rect x="34" y="34" width="110" height="26" rx="13" fill="{accent}" opacity="0.22"/>
  <text x="89" y="51" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" font-weight="700" fill="{accent}" letter-spacing="1.2">{badge}</text>
  <path d="M54 115 L150 115 M54 127 L115 127" stroke="{accent}" stroke-width="4" stroke-linecap="round"/>
  <foreignObject x="34" y="148" width="232" height="145">
    <div xmlns="http://www.w3.org/1999/xhtml" style="font-family:Segoe UI, Arial, sans-serif; color:#FFFFFF; font-size:26px; font-weight:800; line-height:1.2;">{title}</div>
  </foreignObject>
  <line x1="34" y1="330" x2="266" y2="330" stroke="#FFFFFF" stroke-opacity="0.18" stroke-width="1"/>
  <text x="34" y="358" font-family="Segoe UI, Arial, sans-serif" font-size="14" font-weight="600" fill="#CBD5E1">{author}</text>
  <text x="34" y="388" font-family="Segoe UI, Arial, sans-serif" font-size="11" font-weight="600" fill="{accent}" letter-spacing="1">LIBRASPACE EDITION</text>
</svg>"""


def generate_assets():
    os.makedirs(COVERS_DIR, exist_ok=True)
    os.makedirs(IMAGES_DIR, exist_ok=True)
    for filename, title, author, bg, accent, badge in COVERS:
        with open(os.path.join(COVERS_DIR, filename), "w", encoding="utf-8") as f:
            f.write(_make_cover_svg(title, author, bg, accent, badge))

    # Hero illustration (warm modern library desk + stacked books + glowing lamp)
    hero_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 420" width="640" height="420">
  <defs>
    <radialGradient id="lampGlow" cx="72%" cy="35%" r="55%">
      <stop offset="0%" stop-color="#FBBF24" stop-opacity="0.55"/>
      <stop offset="60%" stop-color="#F59E0B" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="#1D2238" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#181C30"/>
      <stop offset="100%" stop-color="#272146"/>
    </linearGradient>
  </defs>
  <rect width="640" height="420" rx="22" fill="url(#bgGrad)"/>
  <rect width="640" height="420" rx="22" fill="url(#lampGlow)"/>
  <!-- Bookshelves background -->
  <g opacity="0.28">
    <rect x="30" y="40" width="22" height="110" rx="3" fill="#818CF8"/>
    <rect x="56" y="54" width="18" height="96" rx="3" fill="#F59E0B"/>
    <rect x="78" y="36" width="24" height="114" rx="3" fill="#38BDF8"/>
    <rect x="106" y="48" width="20" height="102" rx="3" fill="#A78BFA"/>
    <rect x="130" y="60" width="22" height="90" rx="3" fill="#34D399"/>
    <rect x="164" y="44" width="22" height="106" rx="3" fill="#F472B6"/>
    <rect x="190" y="52" width="18" height="98" rx="3" fill="#60A5FA"/>
    <rect x="20" y="150" width="230" height="10" rx="4" fill="#64748B"/>
    <rect x="34" y="180" width="24" height="112" rx="3" fill="#FB923C"/>
    <rect x="62" y="196" width="20" height="96" rx="3" fill="#818CF8"/>
    <rect x="86" y="184" width="22" height="108" rx="3" fill="#2DD4BF"/>
    <rect x="112" y="190" width="18" height="102" rx="3" fill="#FBBF24"/>
    <rect x="134" y="176" width="26" height="116" rx="3" fill="#6366F1"/>
    <rect x="20" y="292" width="230" height="10" rx="4" fill="#64748B"/>
  </g>
  <!-- Desk -->
  <rect x="0" y="335" width="640" height="85" fill="#131626"/>
  <rect x="0" y="335" width="640" height="4" fill="#5B4CE2" opacity="0.5"/>
  <!-- Stacked Books on Desk -->
  <rect x="320" y="295" width="185" height="40" rx="6" fill="#312E81"/>
  <rect x="326" y="302" width="165" height="6" rx="3" fill="#A5B4FC" opacity="0.5"/>
  <rect x="336" y="257" width="160" height="38" rx="6" fill="#1E3A8A"/>
  <rect x="344" y="264" width="135" height="6" rx="3" fill="#93C5FD" opacity="0.5"/>
  <rect x="352" y="223" width="136" height="34" rx="6" fill="#5B4CE2"/>
  <rect x="360" y="230" width="110" height="5" rx="2.5" fill="#E0E7FF" opacity="0.6"/>
  <!-- Open Book -->
  <path d="M170 326 Q230 306 285 326 L285 270 Q230 250 170 270 Z" fill="#F8FAFC"/>
  <path d="M285 326 Q340 306 400 326 L400 270 Q340 250 285 270 Z" fill="#E2E8F0"/>
  <!-- Desk Lamp -->
  <rect x="515" y="318" width="68" height="17" rx="8" fill="#475569"/>
  <path d="M549 318 L549 160 Q549 125 510 125 L475 125" fill="none" stroke="#94A3B8" stroke-width="8" stroke-linecap="round"/>
  <path d="M445 125 L500 125 L515 162 L430 162 Z" fill="#5B4CE2"/>
  <polygon points="432,162 513,162 555,335 388,335" fill="#FBBF24" opacity="0.14"/>
</svg>"""
    with open(os.path.join(IMAGES_DIR, "hero-library.svg"), "w", encoding="utf-8") as f:
        f.write(hero_svg)

    # Student reader illustration
    reader_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 220" width="280" height="220">
  <circle cx="150" cy="110" r="92" fill="#EEF0FF"/>
  <circle cx="150" cy="76" r="28" fill="#FDBA74"/>
  <path d="M122 72 Q150 38 178 72 Q178 52 150 46 Q122 52 122 72 Z" fill="#1E293B"/>
  <path d="M104 176 Q108 122 150 122 Q192 122 196 176 Z" fill="#5B4CE2"/>
  <rect x="108" y="138" width="84" height="54" rx="8" fill="#FFFFFF" stroke="#5B4CE2" stroke-width="3"/>
  <line x1="150" y1="138" x2="150" y2="192" stroke="#5B4CE2" stroke-width="3"/>
  <circle cx="62" cy="64" r="14" fill="#DDD6FE"/>
  <circle cx="232" cy="58" r="10" fill="#BFDBFE"/>
</svg>"""
    with open(os.path.join(IMAGES_DIR, "student-reader.svg"), "w", encoding="utf-8") as f:
        f.write(reader_svg)


if __name__ == "__main__":
    generate_assets()
    print("Generated SVG covers and illustrations.")
