# ONYX Brand Identity

- **Status:** Shipped
- **Updated:** 2026-12-08
- **Supersedes:** the cyan/violet gradient direction previously drafted in this file

ONYX uses one identity: **Obsidian & Brass**. A cut-ring mark, an Instrument
Serif wordmark, warm stone surfaces, bone type, and a single restrained brass
accent. No gradients, glow, cyan, violet, or emoji.

---

## The Mark

The mark is a faceted ring cut from stone. Its silhouette is an octagonal ring;
the upper-right facet carries a split brass crown. It reads simultaneously as a
gemstone (onyx), a seal (security), and a lens (intelligence) without resorting
to a shield, lock, eye, or hexagon.

The ring is drawn in `currentColor`, so it inherits the surrounding text color
on obsidian, bone, and brass surfaces. The brass crown stays fixed.

| Variant | Use |
|---|---|
| `default` | 24px and above. Split crown with light and shadow faces. |
| `mini` | 16–24px and dense chrome. A single facet keeps the crown from muddying. |

| Facet | Use |
|---|---|
| `brass` | Obsidian and bone surfaces. Light `#e0c06d`, shadow `#a37128`. |
| `deep` | Brass surfaces. Light `#8a6423`, shadow `#4a3a1a`. |

### Geometry

- View box: `8 8 48 48`, cropped to the visible silhouette.
- Outer form: octagonal ring with an inner radius of `17.5`.
- Cut: upper-right facet split at `52.5 23.5`, with a hairline seam.
- Clear space: at least half the mark height on every side.
- Minimum size: `16px` with the `mini` variant; `24px` for the split crown.

---

## The Lockup

The ring replaces the letter **O**; the wordmark is the literal **NYX**. The
lockup is set in Instrument Serif and stays geometrically aligned at every size.

| Property | Value |
|---|---|
| Ring height | `0.72em` |
| Ring-to-wordmark gap | `0.055em` |
| Wordmark | Instrument Serif 400, `line-height: 0.8`, tracking `0.005em` |
| Tagline | JetBrains Mono, uppercase, `font-size: max(7px, 0.125em)` |
| Tagline tracking | `0.27em` |
| Tagline offset | `max(6px, 0.14em)` |

Default tagline: **Security Intelligence**. The tagline is optional; navigation
and footer placements use the lockup without it.

`size` accepts a number (pixels) or any CSS length string for responsive
layouts. When no variant is supplied, the lockup switches to the `mini` mark at
`24px` and below.

```jsx
import { OnyxLogo, OnyxLockup } from "../components/common";

<OnyxLogo className="h-10 w-10" variant="default" facet="brass" />
<OnyxLockup size={72} tagline="Security Intelligence" />
<OnyxLockup size={44} tagline={false} className="text-white" />
```

---

## Color

The palette is defined once in `src/index.css` and mirrored in
`tailwind.config.js`.

| Token | Value | Usage |
|---|---|---|
| Obsidian canvas | `#0b0c0d` | Page background |
| Surface | `#111314` | Panels and rails |
| Raised | `#17191a` | Cards and elevated rows |
| Hairline | `rgba(244, 241, 234, 0.08)` | Dividers and borders |
| Bone | `#f4f1ea` | Primary type, ring on dark |
| Fog | `#a8a59c` | Secondary type |
| Mute | `#74716a` | Metadata and labels |
| Brass | `#d3a747` | Accent, rules, facet highlights |
| Brass soft | `rgba(211, 167, 71, 0.12)` | Selected and highlighted surfaces |
| Jade | `#5daf78` | Success and resolved states |
| Crimson | `#d06f66` | Critical and destructive states |
| Deep brass | `#8a6423` | Facet on brass surfaces |
| Ink | `#1b1c1e` | Type and ring on bone or brass |

### Surface matrix

| Surface | Ring | Facet | Example |
|---|---|---|---|
| Obsidian | Bone or white | `brass` | Landing, auth, app chrome, PDF |
| Bone | Ink | `brass` | Light documents and print |
| Brass | Ink | `deep` | Brass-filled panels and badges |

---

## Typography

| Role | Family | Notes |
|---|---|---|
| Display | Instrument Serif | Headlines and the wordmark |
| Body | Instrument Sans Variable | Interface and prose |
| Data and labels | JetBrains Mono Variable | Metadata, eyebrow labels, code |

Taglines and eyebrow labels are uppercase with wide tracking. Body copy stays
sentence case.

---

## Assets

| File | Purpose |
|---|---|
| `public/favicon.svg` | 64px rounded-square favicon with the mini ring |
| `public/onyx-logo.svg` | Outlined full lockup, `163.96 × 56`, no tagline |
| `public/email-lockup.png` | `591 × 180` (`197 × 60` @3x) rasterised lockup for email headers, which strip webfonts and inline SVG. Regenerate with `npm run brand:email-lockup`; the artwork is `onyx-logo.svg` plus the mono tagline, so it cannot drift from the site. |
| `public/onyx-avatar.png` | `1024 × 1024` profile image on obsidian |
| `public/onyx-avatar-light.png` | `1024 × 1024` profile image on bone |
| `public/og-onyx.png` | `1200 × 630` social card |
| `public/icon-192.png` | PWA icon |
| `public/icon-512.png` | PWA icon |
| `public/maskable-512.png` | Maskable PWA icon with safe-zone padding |
| `public/apple-touch-icon.png` | `180 × 180` iOS home screen icon |
| `public/site.webmanifest` | PWA manifest and icon declarations |

`index.html` references the favicon, Apple touch icon, manifest, and Open
Graph/Twitter image metadata.

---

## Applied Surfaces

| Surface | Placement |
|---|---|
| Landing navbar | `OnyxLockup` at 44px |
| Auth brand panel | `OnyxLockup` at 52px; mini mark in the mobile header |
| App loading screen | `OnyxLockup` at 72px |
| About page | `OnyxLockup` at 40px; mark in the closing call to action |
| Terms, Privacy, Data Policy, Docs | `OnyxLockup` at 40px without tagline |
| Sidebar | 32px icon beside the literal `ONYX` wordmark |
| Landing footer | `OnyxLockup` at 36px without tagline |
| Report PDF | Ring-as-O lockup on the obsidian cover and closing page. The browser PDF embeds `onyx-logo.svg`; the backend PDF sets NYX in the embedded Instrument Serif (`backend/assets/fonts/`, OFL) at the same 0.72em ring / 0.055em gap metrics. |

The compact app footer and sidebar marks deliberately pair the ring with plain
text rather than the full lockup so dense chrome stays legible. The landing
footer has room for the primary lockup and uses it.

---

## Rules

1. Draw the ring in `currentColor`; never hard-code bone or ink in the React
   component.
2. Keep the brass crown. Do not recolor it to match monochrome text.
3. Use `facet="deep"` only on brass surfaces.
4. Use `variant="mini"` at `24px` and below.
5. Do not add gradients, shadows, glows, or outlines to the mark.
6. Do not rotate, stretch, or crop the ring; do not place the wordmark inside
   the ring.
7. Do not set the wordmark in another face. The only literal **ONYX** beside
   the ring is the compact sidebar and app footer mark, which pairs the mark
   with plain interface text rather than the display lockup.
8. Keep the specified clear space and minimum sizes.

---

## Verification

- `npm run lint` passes.
- `npm run build` passes.
- `npx vitest run` passes.
- Visual checks cover the landing page, auth desktop and mobile, loading screen,
  About, legal/docs headers, sidebar, footer, public SVG, favicon at
  16/32/64px, social card, PWA icons, and the report cover.
