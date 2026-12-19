# Template library — image-prompt

Prepend `{BRAND_DNA}` (the 50–75-word prompt modifier from the brand kit) to every template. Placeholders: `{PRODUCT}`, `{HEADLINE}` (< 10 words), `{SUBHEAD}` (1 sentence), `{BRAND}`, `{HEX_BG}`, `{HEX_TEXT}`, `{HEX_ACCENT}`, `{PERSON}`, `{RATIO}` (the frame: 4:5 / 1:1 / 9:16 — the call's `aspect_ratio`: 4:5 and 9:16 → `portrait`, 1:1 → `square`; a wide carousel background → `landscape`). When a reference is needed, `reference_image_urls` is REQUIRED and the prompt starts with `Use the attached images as brand reference. Match the exact product colors, typography style, and brand tone precisely.` (below: `[REF]`). Draft first, then refine the chosen one.

## Top techniques for marketing (15)
1–6 create from scratch, 7–15 edit an existing image (the original photo is REQUIRED). Format: name — when · reference · prompt.

**1. Portrait (founder / expert)** — "about us", an expert carousel cover · reference: the real person's photo (never a made-up face for a real person).
`A confident {PERSON} with {FEATURE}, making direct eye-contact with the camera, in {ENV: modern office with floor-to-ceiling windows}, shot on 85mm portrait lens on medium format film, dramatic window lighting from the left creating a rim light effect, shallow depth of field, negative space on the {SIDE} third for text. {RATIO} aspect ratio. No text.`

**2. Product (hero)** — catalogue, sales post, banner · reference: 1–3 product photos.
`[REF] {PRODUCT} on a {SURFACE: dark reflective / matte stone / linen}, studio product photography, controlled softbox lighting from upper left, macro lens for sharp detail on the {LABEL}, subtle shadows adding dimension, clean {HEX_BG} background. Do not change product shape or label. {RATIO} aspect ratio.`

**3. Architecture / interior** — shop, branch, office post · reference: optional.
`{SPACE: modern retail interior / glass storefront} with {MATERIALS}, golden hour light reflecting on glass and {SURFACE}, wide-angle architectural photography, straight verticals, no people, empty wall space for text. {RATIO} aspect ratio.`

**4. Landscape (background)** — story background, wide carousel background · no reference.
`{SCENE: alpine lake / dunes / skyline} at sunrise with warm golden light, crystal clear {WATER/AIR} showing perfect reflections, foreground {ROCKS/GRASS} as compositional anchor, calm negative space in the {ZONE} for text overlay. No text, no people. {RATIO} aspect ratio.`

**5. Street / lifestyle (UGC)** — "a real customer" feeling · reference: optional.
`{PERSON} {ACTION: holding {PRODUCT}} at {PLACE: a sidewalk café}, candid moment with genuine expression, not posed, soft afternoon light filtering through street trees, authentic street scene feeling, 35mm lens, slightly imperfect framing, natural skin texture. {RATIO} aspect ratio.`

**6. Abstract background** — premium banner, carousel slide 1 · no reference.
`Flowing {MATERIAL: liquid metal / silk} forms intertwined with {SECONDARY: crystal structures} in {HEX_ACCENT} and {HEX_BG}, dramatic lighting creating depth and shadow, {HEX_BG} background, no recognisable objects, 40% calm negative space for text. No text. {RATIO} aspect ratio.`

**7. Portrait enhancement** — a phone photo → a post.
`Enhance skin texture to appear naturally smooth while maintaining realistic pores and character lines, adjust lighting to create a subtle rim lighting effect on hair, brighten eyes slightly for more engagement, maintain authentic facial expression and natural skin tones. Do not change face shape or background.`

**8. Background replacement** — one photo → 10 brand settings.
`Replace the background with {NEW_BG: bright modern showroom in {HEX_BG} tones}, maintain natural lighting on the subject, preserve original subject shadows and reflections, clean edges around hair and product, keep perspective consistent. Do not alter the subject.`

**9. Colour grading** — the feed in one palette.
`Apply cinematic color grading with warm highlights and cool shadows tinted toward {HEX_ACCENT}, enhance golden hour warmth while maintaining natural skin tones, increase contrast slightly, preserve product colors exactly. Keep composition intact.`

**10. Clothing swap** — one model, a whole collection · + a clothing reference.
`Replace the {PERSON}'s {OLD_ITEM} with {NEW_ITEM from the attached reference}, maintaining natural fabric drape and fit, preserve original body proportions and posture, ensure the new clothing follows the natural light and shadow patterns from the original image. Keep face, hair and background unchanged.`

**11. Style transfer** — a holiday / art post.
`Transform into {STYLE: an impressionist oil painting / flat vector illustration in {HEX_ACCENT} and {HEX_BG}}, visible {brush strokes / clean shapes} and soft color blending, maintain subject recognition and composition, emphasize light and color over precise detail.`

**12. Relighting** — a flat photo → studio.
`Add {LIGHT: dramatic side lighting from camera left} to enhance {facial structure / product edges}, keep lighting consistent with the existing environment and shadows, do not change the face, pose or background.`

**13. Object removal** — a stray object, a foreign logo.
`Remove the {OBJECT} from the {AREA} while seamlessly filling the area with {FILL: contextually appropriate scenery / plain {HEX_BG} wall / sky}, maintain natural lighting, texture and perspective, keep everything else identical.`

**14. Atmosphere** — a seasonal mood.
`Add subtle {ATMOSPHERE: morning mist / falling snow / warm haze} for an enhanced sense of place and depth, keep intensity low and natural, keep existing elements, colors and composition intact.`

**15. Professional retouch** — the final portrait for an ad.
`Refine skin while preserving character lines and natural texture, enhance eyes, balance exposure across the face, remove temporary blemishes only, result must look like natural studio photography, favor authenticity over perfection.`

## Ad format templates (static ads)
The template name = the ad format — say it in your proposal. Product templates get 1–3 real product photos. These templates put the text in quotes for a model that renders text — allowed only within the `text-layer` limits (Latin, ≤ 12 words in total, ≤ 3 blocks). **Otherwise — and always for Uzbek copy (oʻ gʻ, Cyrillic, prices, phones) — replace every quoted text with "empty {zone} reserved for text", add `no text`, and set the text with `design_text_layer`** (`text-layer`); F3 and F7 always go this way. **The logo is never drawn by the model:** where a template says "logo", ask for an empty corner and place the brand kit's logo file with `design_text_layer`. Text limits: headline < 10 words, subtitle 1 sentence, quote 2–3 sentences.

**F1. Headline** — an announcement, a new product · 4:5.
`[REF] Create: a static ad with a {HEX_BG} background. Top third: large bold sans-serif headline in {HEX_TEXT} reading "{HEADLINE}". Below in smaller text: "{SUBHEAD}". Bottom half: {PRODUCT} on a {SURFACE} with {DETAILS: soft shadow, a few props}. Shot at 50mm f/2.8 from slightly above. Empty bottom-right corner for the logo. Clean, authoritative. 4:5 aspect ratio.`

**F2. Offer / discount** — a promotion, a limited offer · 1:1 / 4:5.
`[REF] Create: a static ad on solid {HEX_BG}. Top: bold condensed headline "{HEADLINE: 30% OFF THIS WEEK}" in {HEX_ACCENT}. Center: {PRODUCT} large, studio-lit, slight 3/4 angle, 85mm f/4, crisp shadow. Bottom: rounded pill button in {HEX_ACCENT} reading "{CTA}" and small gray text "{TERMS}". Breathing room, no clutter. {RATIO} aspect ratio.`

**F3. Stat surround / callout radial** — the product is the sun, the numbers are planets · 1:1.
`[REF] Create: a static ad on a white-to-{HEX_BG_LIGHT} gradient background fading top to bottom. Top: large bold {HEX_TEXT} sans-serif headline "{HEADLINE}". Center: {PRODUCT} on white, soft studio lighting. Floating near the product: a small circular badge reading "{PRICE}" in {HEX_ACCENT}. Flanking the product on both sides: four stat callouts with hand-drawn-style curved arrows in {HEX_ACCENT} pointing toward the product. Left top: "{STAT1}" in oversized bold with "{LABEL1}" below; left bottom: "{STAT2}" / "{LABEL2}"; right top: "{STAT3}" / "{LABEL3}"; right bottom: "{STAT4}" / "{LABEL4}" with five filled gold stars beneath. Bottom foreground: {PROPS}. No brand logo. Clean, informational. 1:1 aspect ratio.`

**F4. Manifesto** — brand values · 1:1.
`[REF] Create: a copy-dominant manifesto ad on a clean white background. No background imagery — text is the entire creative. Top 80%: {12-18 LINES} of copy in {HEX_TEXT} as short punchy sentences with line breaks (NOT paragraphs), left-aligned, one line in {HEX_ACCENT}: "{LINES}". Bottom 20%: {PRODUCT} small, centered, soft shadow. No icons, no badges, no CTA button. The writing IS the ad. 1:1 aspect ratio.` — in Uzbek always the text layer: generate only the product on white.

**F5. Product + comment callout** — social proof · 1:1.
`[REF] Create: Top 55%: {PRODUCT} centered on clean white, studio-lit, shot at 85mm f/2.8 with soft shadow. Bottom 45%: a realistic Facebook-style comment card: round avatar, bold name "{NAME}", comment "{QUOTE, 2-3 sentences, single quotes inside}", then "{TIMEFRAME like 4w} · Like · Reply" in gray with a small heart and "{LIKES}". Should look like an organic screenshot, not designed. 1:1 aspect ratio.` — only a real review; the card in the text layer for Uzbek text.

**F6. Testimonial / pull quote** — a big customer quote · 4:5.
`[REF] Create: a static ad on {HEX_BG}. Top 60%: large serif pull quote in {HEX_TEXT}: "{QUOTE, 2 sentences}" with oversized opening quotation mark in {HEX_ACCENT}; below "— {NAME}, {CITY}" small, five gold stars. Bottom 40%: {PRODUCT} on {SURFACE}, soft daylight from the right, 50mm f/2.8. Empty bottom-left corner for the logo. Warm, trustworthy, editorial. 4:5 aspect ratio.`

**F7. Us vs them** — a comparison with a competitor (unnamed) · 4:5.
`[REF] Create: a two-column comparison ad on white. Headline: "{HEADLINE}". Left header "{BRAND}" in {HEX_ACCENT} with {PRODUCT} and four green-check rows: "{PRO1}" ... "{PRO4}". Right header "Others" in gray, generic unbranded gray silhouette, four red-X rows: "{CON1}" ... "{CON4}". Thin divider, even spacing, same font both sides, flat studio light. 4:5 aspect ratio.`

**F8. Before / after (UGC)** — showing the result · 1:1 / 9:16.
`[REF] Create: a split-screen ad. Left half labeled "BEFORE" in gray caps: {BEFORE_SCENE}, flat phone-camera look, slightly dull. Right half labeled "AFTER" in {HEX_ACCENT} caps: {AFTER_SCENE with PRODUCT}, same framing and subject, warmer light, crisp detail. Thin white divider. Bottom strip: "{HEADLINE}" small bold. Candid, authentic, not polished. {RATIO} aspect ratio.`

**F9. Bullet points / features → benefits** — 3–5 benefits with icons · 4:5.
`[REF] Create: a static ad on {HEX_BG}. Left 50%: {PRODUCT} large, 3/4 angle, softbox from upper left, 85mm, soft shadow. Right 50%: headline "{HEADLINE}" in {HEX_TEXT}, then four bullet rows each with a simple line icon in {HEX_ACCENT}: "{BENEFIT1}" ... "{BENEFIT4}". Equal icon size, left-aligned, generous spacing. Empty top-left corner for the logo. 4:5 aspect ratio.`

**F10. Bundle** — a set, a gift box · 1:1 · reference: 2–3 products.
`[REF] Match each product's exact colors. Create: a flat-lay bundle ad on {SURFACE: pale linen} shot from directly above, 50mm. Arrange {PRODUCT1}, {PRODUCT2}, {PRODUCT3} in a loose triangle with {PROPS}. Top-left: headline "{HEADLINE}" and a small {HEX_ACCENT} tag "{PRICE} · save {SAVING}". Soft even daylight, gentle shadows, no clutter. 1:1 aspect ratio.`

**F11. Negative marketing / myth-bust** — a "don't do this" hook · 4:5.
`[REF] Create: a static ad on {HEX_BG}. Top: bold headline "{HEADLINE: Stop buying X}" with the key word struck through in {HEX_ACCENT}. Below: "{SUBHEAD}". Center: {PRODUCT} as the answer, single dramatic light from the left, dark soft background, 85mm f/2. Bottom: small "{CTA}". Bold, contrarian, confident. 4:5 aspect ratio.`

**F12. Story / Reels cover** — the UI zones kept empty · 9:16.
`[REF] Create: a vertical story. Top 15% and bottom 20% kept empty, plain {HEX_BG}. Middle zone: {PRODUCT or PERSON} centered, soft window light from the right, 35mm, shallow depth. One short headline "{HEADLINE}" in bold {HEX_TEXT} above the subject inside the middle zone. No other text, no logo. 9:16 aspect ratio.`

## Quick check
`{BRAND_DNA}` first · every `{...}` filled · headline < 10 words (or moved to the text layer) · camera + frame given · the reference attached · no quotes inside quotes · a draft first · the prompt goes into the design log.
