# UI/UX Design Brief (v2)

Related: APP_FLOW.md, TRD.md
Rule: all colors, sizes, and spacing come from the tokens below. Do not introduce new values without updating this file.

## 1. Principles
1. Calm and trustworthy: light surfaces, one accent color, no decoration.
2. Readable in every script: generous line height for Indic scripts.
3. Safety states are unmistakable: emergency is red, refusal is amber.
4. Mobile first: design at 360 px width, scale up.

## 2. Color tokens

Contrast values are targets for WCAG AA (4.5:1 for text). Verify with a contrast checker when implementing.

| Token | Hex | Use |
|---|---|---|
| `--bg` | `#F8FAFC` | Page background |
| `--surface` | `#FFFFFF` | Cards, composer, modals |
| `--surface-muted` | `#F1F5F9` | Chips, code, quiet blocks |
| `--border` | `#E2E8F0` | Dividers and card borders |
| `--text` | `#0F172A` | Primary text |
| `--text-muted` | `#475569` | Secondary text |
| `--primary` | `#0F766E` | Buttons, links, headings accent (white text on it passes AA) |
| `--primary-hover` | `#115E59` | Hover and pressed |
| `--primary-soft` | `#F0FDFA` | Soft highlight background |
| `--primary-border` | `#99F6E4` | Soft highlight border |
| `--emergency` | `#B91C1C` | Emergency text and buttons |
| `--emergency-bg` | `#FEF2F2` | Emergency card background |
| `--emergency-border` | `#FECACA` | Emergency card border |
| `--warning` | `#92400E` | Refusal and experimental text |
| `--warning-bg` | `#FFFBEB` | Refusal and experimental background |
| `--warning-border` | `#FDE68A` | Refusal and experimental border |
| `--success` | `#15803D` | Feedback thanks state |
| `--focus` | `#0F766E` | Focus ring (2 px outline, 2 px offset) |

Rules: never use color alone to carry meaning (pair with icon and text). Dark mode is out of scope for v1.

## 3. Typography

| Script | Font family (with fallback) |
|---|---|
| Latin | `Inter, system-ui, sans-serif` |
| Devanagari (hi) | `"Noto Sans Devanagari", sans-serif` |
| Odia (or) | `"Noto Sans Oriya", sans-serif` |
| Bengali (bn) | `"Noto Sans Bengali", sans-serif` |
| Telugu (te) | `"Noto Sans Telugu", sans-serif` |
| Tamil (ta) | `"Noto Sans Tamil", sans-serif` |

Loading: request only the font for the active language plus Inter, with `display=swap`. Apply the script font via `html[lang="xx"]`.

| Style | Size / line height | Weight |
|---|---|---|
| Page title | 20 px / 28 px | 600 |
| Card heading | 17 px / 26 px | 600 |
| Body (Latin) | 16 px / 24 px | 400 |
| Body (Indic scripts) | 17 px / 30 px | 400 |
| Small, captions, citations | 13 px / 20 px | 400 |
| Button label | 15 px / 20 px | 500 |

Minimum font size anywhere is 13 px. Do not use italics for Indic text.

## 4. Spacing, shape, elevation
- Spacing scale (4 px base): 4, 8, 12, 16, 24, 32, 48. Use only these.
- Page horizontal padding: 16 px (mobile), 24 px (tablet and up).
- Card padding 16 px; gap between cards 16 px.
- Radius: 8 px (chips, inputs), 12 px (cards, modals), 9999 px (pills, avatar).
- Borders: 1 px `--border`. Shadow only on the composer and modals: `0 1px 3px rgba(15,23,42,0.08)`.
- Max content width 720 px (tablet), 760 px (desktop).

## 5. Components

### Header
64 px tall, white surface, bottom border. Left: app title. Right: language switcher and About button. Sticky.

### Language switcher
Button showing native name and a chevron; menu lists six languages with native name and English name. Experimental languages carry a small warning-colored tag.

### Composer
Fixed bottom, white surface, top border, safe-area padding. Input: 8 px radius, 1 px border, 44 px minimum height. Icon buttons 44 by 44 px. Send is a filled `--primary` button; mic and clear are ghost buttons.

### Quick topic chip
Pill, `--surface-muted` background, `--text` label, 36 px tall, horizontal scroll on mobile. Hover: `--primary-soft` with `--primary-border`.

### User message bubble
Right aligned, `--primary` background, white text, 12 px radius, max width 85%.

### Answer card
White surface, 1 px border, 12 px radius. Summary paragraph first. Section headings in `--primary` at card heading size. Bullets use a 6 px primary dot. Disclaimer in small muted text above a divider. Action row below.

### Citation badge
Inline superscript-sized pill, 20 px, `--primary-soft` background, `--primary` text, 1 px `--primary-border`.

### Source row
Number badge, title, authority and section in muted small text, external-link icon. Highlight with `--primary-soft` when its badge is tapped.

### Emergency card
`--emergency-bg`, 2 px `--emergency-border`, shield-alert icon, bold message, two large call buttons (`--emergency` background, white text, 48 px tall).

### Refusal card and experimental banner
`--warning-bg`, 1 px `--warning-border`, info icon, `--warning` text.

### Out-of-scope and error cards
White surface, neutral border, muted icon. Error card has a Retry button (outlined, primary).

### Loading skeleton
Three pulsing bars in `--surface-muted`. Disable pulse under `prefers-reduced-motion`.

### Audio player
Inline row: play or pause (44 px), stop, speed toggle, thin progress bar. Visible only when audio is available.

### Feedback buttons
Two ghost icon buttons with labels. After selection the chosen one turns `--success` with the text "Thank you".

### Modal
Centered, 12 px radius, max width 560 px, backdrop `rgba(15,23,42,0.5)`. Traps focus, closes on Escape and backdrop click.

## 6. Icons
lucide-react, 20 px default, 1.75 stroke. Set in use: `Mic`, `MicOff`, `Send`, `X`, `Volume2`, `Pause`, `Square`, `ThumbsUp`, `ThumbsDown`, `ShieldAlert`, `Info`, `BookOpen`, `ExternalLink`, `ChevronDown`, `Globe`, `Phone`, `RotateCcw`.

## 7. Motion
Only simple transitions: 150 ms ease for hover and color, 200 ms for modal fade. No auto-scrolling animations longer than 300 ms. Respect `prefers-reduced-motion`.

## 8. Tailwind mapping
Define tokens in `tailwind.config.js` under `theme.extend.colors` using the names above (`bg`, `surface`, `primary`, `emergency`, `warning`, and so on) and expose them as CSS variables in `styles/tokens.css`. Components use token classes, never raw hex values.

## 9. Content tone
Plain, short sentences, no jargon, no exclamation marks, no emojis. Disclaimers use the same wording across languages as defined in `config/languages.yaml`.
