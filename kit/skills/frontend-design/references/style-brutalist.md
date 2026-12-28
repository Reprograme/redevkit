# Style: Industrial Brutalist

> Variant of the `frontend-design` skill. Use when the brief calls for raw, terminal/industrial, data-heavy aesthetics. "Section N" refers to the section map in the skill's `SKILL.md`; the numbered parts below are "part N of this file".
>
> **Precedence:** Choosing this variant is the explicit brief for the visual devices this file names: for those it overrides the matching Section 9 bans and pre-flight boxes. It never overrides the contrast minimums (Section 8.B), reduced motion and pause controls (Section 6.B), the em-dash ban (Section 9.G) or the rule that labels and figures carry real data (Sections 4.9 and 9.F).

## 1. Skill Meta

**Name:** Industrial Brutalism & Tactical Telemetry Interface Engineering
**Description:** Advanced proficiency in architecting web interfaces that synthesize mid-century Swiss Typographic design, industrial manufacturing manuals, and retro-futuristic aerospace/military terminal interfaces. This discipline requires absolute mastery over rigid modular grids, extreme typographic scale contrast, purely utilitarian color palettes, and the programmatic simulation of analog degradation (halftones, CRT scanlines, bitmap dithering). The objective is to construct digital environments that project raw functionality, mechanical precision, and high data density, deliberately discarding conventional consumer UI patterns.

## 2. Visual Archetypes

The design system operates by merging two distinct but highly compatible visual paradigms. **Pick ONE per project and commit to it. Do not alternate or mix both modes within the same interface.**

### 2.1 Swiss Industrial Print

Derived from 1960s corporate identity systems and heavy machinery blueprints.

* **Characteristics:** High-contrast light modes (newsprint/off-white substrates). Reliance on monolithic, heavy sans-serif typography. Unforgiving structural grids outlined by visible dividing lines. Aggressive, asymmetric use of negative space punctuated by oversized, viewport-bleeding numerals or letterforms. Heavy use of primary red as an alert/accent color.

### 2.2 Tactical Telemetry & CRT Terminal

Derived from classified military databases, legacy mainframes, and aerospace Heads-Up Displays (HUDs).

* **Characteristics:** Dark substrate only (a light second mode only when the user asks to follow the system scheme: Color mode, below). High-density tabular data presentation. Absolute dominance of monospaced typography. Integration of technical framing devices (ASCII brackets, crosshairs). Application of simulated hardware limitations (phosphor glow, scanlines, low bit-depth rendering).

## 3. Typographic Architecture

Typography is the primary structural and decorative infrastructure. Imagery is secondary. The system demands extreme variance in scale, weight, and spacing.

### 3.1 Macro-Typography (Structural Headers)

* **Classification:** Neo-Grotesque / Heavy Sans-Serif.
* **Optimal Web Fonts:** Neue Haas Grotesk (Black), Inter Display (Black), Archivo Black, Roboto Flex (Heavy), Monument Extended. Plain `Inter` only under the Section 4.1 override.
* **Implementation Parameters:**
  * **Scale:** Deployed at massive scales using fluid typography (e.g., `clamp(4rem, 2rem + 8vw, 10rem)`: `rem` bounds and a maximum at most 2.5× the minimum keep the text zoomable to 200%, WCAG 1.4.4).
  * **Tracking (Letter-spacing):** Extremely tight, often negative (`-0.03em` to `-0.06em`), forcing glyphs to form solid architectural blocks.
  * **Leading (Line-height):** Highly compressed (`0.85` to `0.95`).
  * **Casing:** Exclusively uppercase for structural impact.

### 3.2 Micro-Typography (Data & Telemetry)

* **Classification:** Monospace / Technical Sans.
* **Optimal Web Fonts:** JetBrains Mono, IBM Plex Mono, Space Mono, VT323, Courier Prime.
* **Implementation Parameters:**
  * **Scale:** Fixed and small (`0.625rem` to `0.875rem`, which is `10px` to `14px` at the default base size).
  * **Tracking:** Generous (`0.05em` to `0.1em`) to simulate mechanical typewriter spacing or terminal matrices.
  * **Leading:** Standard to tight (`1.2` to `1.4`).
  * **Casing:** Exclusively uppercase. Used for all metadata, navigation, unit IDs, and coordinates.

### 3.3 Textural Contrast (Artistic Disruption)

* **Classification:** High-Contrast Serif.
* **Optimal Web Fonts:** Playfair Display, EB Garamond, Times New Roman.
* **Implementation Parameters:** Used exceedingly sparingly. Must be subjected to heavy post-processing (halftone filters, 1-bit dithering) to degrade vector perfection and create textural juxtaposition against the clean sans-serifs.

## 4. Color System

The color architecture is uncompromising. Gradients (except the CRT scanlines below), soft drop shadows, and modern translucency are strictly prohibited. Colors simulate physical media or primitive emissive displays.

**CRITICAL: Choose ONE substrate palette per project and use it consistently. Never mix light and dark substrates within the same interface.**

**Color mode (Section 6.C):** single mode is part of this variant. The brief or `DESIGN.md` choosing it is the explicit instruction Section 6.C asks for; record the mode in `DESIGN.md` and declare only its scheme, `color-scheme: light` or `dark` (Section 8.A). When the user wants the system scheme followed as well, the other substrate's colors become the second mode under `prefers-color-scheme` (same typography, grid and rules), switched for the whole page, never as sections side by side (Section 4.11).

**Red on text (Section 8.B):** small red text needs 4.5:1. `#E61919` reaches 4.2:1 on `#F4F4F0` and 3.8:1 on `#EAE8E3`, `#FF2A2A` 3.4:1 and 3.1:1, and on the dark substrates `#E61919` reaches only 4.0 to 4.3:1. Use either red for lines, strike-throughs and large text (3:1 is enough there); for small red text use `#C41010` on the light substrates (5.0:1 or more) and `#FF2A2A` on the dark ones (5.0:1 or more).

### If Swiss Industrial Print (Light)

* **Background:** `#F4F4F0` or `#EAE8E3` (Matte, unbleached documentation paper).
* **Foreground:** `#050505` to `#111111` (Carbon Ink).
* **Accent:** `#E61919` or `#FF2A2A` (Aviation/Hazard Red). This is the ONLY accent color. Used for strike-throughs, thick structural dividing lines, or vital data highlights (small text in red: `#C41010`, see above).

### If Tactical Telemetry (Dark)

* **Background:** `#0A0A0A` or `#121212` (Deactivated CRT. Avoid pure `#000000`).
* **Foreground:** `#EAEAEA` (White phosphor). This is the primary text color.
* **Accent:** `#E61919` or `#FF2A2A` (Aviation/Hazard Red). Same red, same rules (small text in red: `#FF2A2A` only).
* **Terminal Green (`#4AF626`):** Optional. Use ONLY for a single specific UI element (e.g., one status indicator or one data readout) — never as a general text color. If it doesn't serve a clear purpose, omit it entirely.

## 5. Layout and Spatial Engineering

The layout must appear mathematically engineered. It rejects conventional web padding in favor of visible compartmentalization.

* **The Blueprint Grid:** Strict adherence to CSS Grid architectures. Elements do not float; they are anchored precisely to grid tracks and intersections.
* **Visible Compartmentalization:** Extensive utilization of solid borders (`1px` or `2px solid`) to delineate distinct zones of information. Horizontal rules (`<hr>`) frequently span the entire container width to segregate operational units.
* **Bimodal Density:** Layouts oscillate between extreme data density (tightly packed monospace metadata clustered together) and vast expanses of calculated negative space framing macro-typography.
* **Geometry:** Absolute rejection of `border-radius`. All corners must be exactly 90 degrees to enforce mechanical rigidity.

## 6. UI Components and Symbology

Standard web UI conventions are replaced with utilitarian, industrial graphic elements.

* **Syntax Decoration:** Utilization of ASCII characters to frame data points.
  * *Framing:* `[ DELIVERY SYSTEMS ]`, `< RE-IND >`
  * *Directional:* `>>>`, `///`, `\\\\`
* **Industrial Markers:** Prominent integration of registration (`®`), copyright (`©`), and trademark (`™`) symbols functioning as structural geometric elements rather than legal text.
* **Technical Assets:** Integration of crosshairs (`+`) at grid intersections, repeating vertical lines (barcodes), thick horizontal warning stripes, and technical labels (e.g., `REV 2.6`, `UNIT / D-01`) only when they carry the project's real data (a real revision, a real unit ID); never invented strings or fake-precise figures as decoration (Sections 4.9 and 9.F).

## 7. Textural and Post-Processing Effects

To prevent the design from appearing purely digital, simulated analog degradation is engineered into the frontend via CSS and SVG filters.

* **Halftone and 1-Bit Dithering:** Transforming continuous-tone images or large serif typography into dot-matrix patterns. Achieved via pre-processing or CSS `mix-blend-mode: multiply` overlays combined with SVG radial dot patterns.
* **CRT Scanlines:** For terminal interfaces, applying a `repeating-linear-gradient` to the background to simulate horizontal electron beam sweeps (e.g., `repeating-linear-gradient(0deg, transparent, transparent 2px, rgba(0,0,0,0.1) 2px, rgba(0,0,0,0.1) 4px)`).
* **Mechanical Noise:** A global, low-opacity SVG static/noise filter on a fixed, `pointer-events: none` overlay (never on the scrolling root, Section 6.E) to introduce a unified physical grain across both dark and light modes.

## 8. Web Engineering Directives

1. **Grid Determinism:** Utilize `display: grid; gap: 1px;` with contrasting parent/child background colors to generate mathematically perfect, razor-thin dividing lines without complex border declarations.
2. **Semantic Rigidity:** Construct the DOM using precise semantic tags (`<data>`, `<samp>`, `<kbd>`, `<output>`, `<dl>`) to accurately reflect the technical nature of the telemetry.
3. **Typography Clamping:** Implement CSS `clamp()` functions exclusively for macro-typography to ensure massive text scales aggressively while maintaining structural integrity across viewports.
