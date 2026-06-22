# DAC.digital Brand UI Refresh — Design

Date: 2026-06-19
Status: Approved (direction); UI-only

## Goal

Re-skin the sales-dashboard MCP App to dac.digital branding — light neutral base
with the signature orange→magenta gradient as the hero accent, Poppins type, and
a polished, "super appealing" finish. **UI only**: no change to tools, data, the
SEP-1865 protocol wiring, or behavior. Tests + lint stay green.

## Locked decisions

1. **Direction:** light base + dac gradient used boldly on the revenue chart,
   active states, and KPI accents.
2. **Delta colors:** green ↑ for positive, dac coral-red `#FF3F44` ↓ for negative
   (the brand palette has no green; green stays for the growth convention).
3. **Poppins delivery:** Google Fonts **allowlist** — declare
   `fonts.googleapis.com` + `fonts.gstatic.com` in the app resource's
   `ResourceCSP.resource_domains`, add a `<link>` in the HTML head, and keep a
   Poppins-first fallback stack. (Base64 `data:` embedding is **not possible**:
   fastmcp's `ResourceCSP` exposes allowed *domains* only — `resource_domains`
   covers "scripts, images, styles, fonts" — with no way to add `data:` to
   `font-src`. Real Poppins therefore loads when the host honors the declaration
   + network is available, or when the viewer has Poppins installed locally;
   otherwise it degrades to the fallback stack.)

## Palette → `config.THEME`

| Key | Value | Note |
|-----|-------|------|
| `bg` | `#F5F5F5` | style-guide near-white |
| `surface` | `#FFFFFF` | |
| `surface_alt` | `#FAFAFA` | |
| `border` | `#E6E6E6` | lightened `#C3C3C3` |
| `grid` | `#EEEEEE` | subtle chart gridlines |
| `text` | `#2D2D2D` | style-guide dark |
| `muted` | `#787878` | style-guide gray |
| `accent` | `#FF2882` | dac magenta — links / selected / sort |
| `accent_soft` | `#FFEAF2` | pink wash for hover/selected bg |
| `positive` | `#16A34A` | green ↑ |
| `negative` | `#FF3F44` | dac coral-red ↓ |
| `grad_from` / `grad_to` | `#FF5508` / `#FF27B8` | 66° hero gradient stops |
| `secondary` | `#1982FF` | dac blue (optional 2nd series) |
| `font` | `"'Poppins', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"` | Poppins-first |

`grad_from`/`grad_to`/`secondary` are added to `THEME` and injected both as CSS
custom properties and into `window.__CONFIG__.theme` so `charts.js` can read the
gradient stops.

## Treatment (the polish)

- **Header:** title in Poppins 600; a thin orange→magenta gradient hairline under
  the header; a small inline-SVG gradient dac mark (recreated — no external logo
  asset) by the title and in the footer.
- **KPI cards:** white cards, value Poppins 600 `#2D2D2D`; delta chips colored
  (green ↑ / coral ↓); the revenue card carries a subtle gradient top hairline to
  anchor the hero metric.
- **Revenue-by-month line:** stroke = gradient (`url(#dacGrad)`), area fill = soft
  gradient at low opacity, dots magenta.
- **Revenue-by-region bars:** magenta fill; **selected** bar = full gradient,
  others dimmed.
- **Top-products / rep bars:** magenta fill; selected row = pink wash.
- **Controls:** active preset & active region = magenta (or gradient on the
  active preset); hover = pink wash; chips = pink wash bg + magenta text/border.
- **Orders table:** magenta sort indicators, subtle row hover.
- **Loading spinner / focus rings:** magenta.

## Files touched

- `src/sales_dashboard/config.py` — new `THEME` values + `grad_from`/`grad_to`/`secondary`.
- `src/sales_dashboard/ui/dashboard.css` — restyle to the palette; gradient usage;
  Poppins weights; footer/header gradient mark styles.
- `src/sales_dashboard/ui/charts.js` — add `<defs><linearGradient id="dacGrad">`
  (66° via x1/y1/x2/y2); line stroke + area use it; bars use gradient when selected.
- `src/sales_dashboard/ui/dashboard.html` — Google Fonts `<link>` (+ `preconnect`)
  in head; small inline-SVG gradient mark in header + footer.
- `src/sales_dashboard/server.py` — set `csp=ResourceCSP(resource_domains=[
  "https://fonts.googleapis.com", "https://fonts.gstatic.com"])` on the dashboard
  resource's `AppConfig`. The content-hash already covers css/js/html so the
  `ui://` URI busts on these edits.

## Testing

- `tests/unit/test_ui_assembly.py` and `tests/integration/test_app_resource.py`
  must stay green (markers substituted, hash busts, mimeType unchanged,
  `_meta.ui.resourceUri` intact).
- **Add** one assertion (integration) that the dashboard resource's `_meta.ui`
  declares the two font domains in its CSP (`fonts.googleapis.com`,
  `fonts.gstatic.com`) — locks in the Poppins-enabling wiring.
- All existing tool/behavior tests unchanged and green; `ruff` + `mypy --strict`
  clean.

## Acceptance criteria

- Dashboard renders in the dac palette with the orange→magenta gradient on the
  revenue line, active region bar, and KPI/header accents; magenta interactive
  states; green↑/coral↓ deltas.
- Poppins renders where the host honors the font-domain CSP / it's installed;
  clean geometric fallback otherwise — layout looks right either way.
- `_meta.ui.csp` declares `fonts.googleapis.com` + `fonts.gstatic.com`.
- Self-contained HTML; tests + lint green; no behavior/data change.
- A render of the real assembled HTML is shown (Artifact) for sign-off.

## Out of scope

Layout restructure, new tools/data, an official logo asset (a simple gradient
mark is recreated inline), dark mode.

## Open questions

None. (If an official dac logo SVG is available later, swap the recreated mark for it.)
