# Cinematic prompt glossary — 53 terms

Natural-language terms that work directly in GPT Image, Nano Banana Pro, FLUX and Seedream (no Midjourney `--ar/--s` parameters). Rule: **1 angle + 1 lens/film + 1–2 light + 1 grade + 1 genre/mood + max 1 booster = ≤ 7 terms.** Word order: the angle first, grade and camera last. A prompt with a person needs 1 expression word.

## 1. Camera angle / shot type (11)
| Term | What it gives | When in marketing |
|---|---|---|
| close-up shot | face/detail in the centre, strong texture | product texture, UGC emotion |
| low angle shot | camera from below, the subject tall and strong | product "hero", banner, sport/auto |
| high angle shot from above | camera from above, the subject small/vulnerable | a "daily life" story, kids/pets |
| wide-angle shot | camera pulled back, the setting visible | lifestyle, interior, shop |
| extreme wide angle | the setting dominates, the person is a dot | banner background, travel |
| bird's-eye / overhead shot | straight down from above | flat-lay product, food |
| fisheye lens | ultra-wide, curved edges | youth stories; **never** in a product catalogue |
| shot from behind | from behind, the gaze into the scene | travel, a "customer's eyes" story |
| full-body shot | head to toe | clothing catalogue |
| dutch angle shot | tilted frame, unease | a dramatic announcement, a club |
| extreme + angle | strengthens the effect | banner backgrounds only |

## 2. Lens / camera / film (8)
| Term | What it gives | When in marketing |
|---|---|---|
| 35mm | street reportage, the "AI look" goes away | lifestyle, UGC |
| shot on an iPhone | ordinary, "a real person" | UGC, reviews, stories |
| Polaroid / disposable camera | retro, intimate, imperfect | nostalgia, youth brands |
| shot on a Canon EOS | neutral professional DSLR | catalogue default |
| Kodak Portra 160/800 | warm skin, soft contrast | people, UGC, lifestyle (160 — day, 800 — evening) |
| CineStill 50/800 | cinematic, neon halo, cool shadows | a dramatic announcement, the city at night |
| Lomography / Lomochrome | imperfect, unexpected colour | fashion, experiments |
| cinematic still | "a frame from a film": wide, muted, atmospheric | premium banner, story narrative |

## 3. Light (15) — 2–3 terms together: source + direction + effect
| Term | What it gives | When in marketing |
|---|---|---|
| golden hour | soft warm golden light, the most photogenic | lifestyle, outdoor products, family |
| morning / noon / sunset / night time | the time of day = light colour and shadow | a story series |
| sunny / overcast / foggy (misty) | hard shadow / flat soft / atmosphere | overcast = catalogue default, misty = dramatic |
| natural lighting | sunlight, the artificial feel goes away | every realistic image |
| light from behind | contour (rim) light, volume | hair/fabric edges |
| silhouette lighting | back light + dark front | a teaser, "coming soon" |
| side lighting | half shadow, texture | product material, premium |
| lighting through glass / a window | window-light patches, intimate | premium portrait, interior |
| shadows on face | blind shadows on the face | premium fashion, perfume |
| neon | coloured artificial light | a night announcement, gadgets |
| black light | UV violet | a club announcement |
| volumetric lighting / light rays | beams of light in the air | dramatic, an "opening" |
| fairy lights | small bokeh balls | holidays, gifts |
| sunstars | sun star-rays | outdoor lifestyle |
| sparks / fiery smoke | sparks, smoke | sport, auto, "power" |

Example: `soft window light from the left, shadows on face, rim light on hair`. One word (`nice lighting`) — no source and no direction, a reject.

## 4. Colour / film grade (10)
| Term | What it gives | When in marketing |
|---|---|---|
| cool-toned color grading | blue-grey, serious, calm | technology, medicine |
| warm tones | yellow-brown, cosy | food, home, family |
| black and white | classic, timeless | premium, retro |
| vintage / muted color tones | low saturation, retro | premium/minimal, cinematic |
| desaturated colors | colourless, harsh | only a dramatic social announcement |
| pastel colors | light, playful | kids, cosmetics, spring |
| "{colour} color tones" | the named colour takes the whole frame | a brand-colour banner |
| dark color tones | dark, moody | premium, night, teaser |
| purple and blue, vintage muted | Blade Runner mood | gadgets/club |
| dark blue and mahogany | heavy, serious | men's brands, leather/wood |

## 5. Atmosphere / genre / material (7)
| Term | What it gives | When in marketing |
|---|---|---|
| cinematic · dramatic · highly detailed | a general booster | **one is enough** |
| rainy / snowing / icy | weather = texture + mood | seasonal campaigns |
| {horror, fantasy, sci-fi, indie, western} film | genre = palette + props | themed announcements |
| cyberpunk / -punk, -core (greencore) | subculture styles | youth, gadgets, fashion |
| Wes Anderson style | pastel + symmetrical retro | cafés, kids' brands |
| happy / sombre / tired / scared | facial expression — breaks the default "neutral" | 1 expression for every person, required |
| candid · everyday life | unstaged | UGC / reviews |

## Contradicting pairs — never in one prompt
| Pair | Why |
|---|---|
| golden hour + neon | warm natural vs cold artificial |
| golden hour + CineStill | warm vs cool film |
| silhouette + close-up | the silhouette removes facial detail |
| desaturated + pastel | colourless vs light colour |
| fisheye + a product catalogue | the shape distorts |
| high angle + a "hero" product | from above = small, hero = tall (needs a low angle) |
| overcast + sunstars / light rays | no sun stars under clouds |
| cinematic + dramatic + highly detailed + epic | noise — keep one |

## Defaults
- **Product:** `overcast soft natural light, side lighting, 85mm, Kodak Portra 160, muted tones`
- **Person:** `golden hour, light from behind, 35mm, Kodak Portra 800` + 1 expression
- **Dramatic:** `silhouette lighting, volumetric light rays, CineStill 800, dark color tones`

## 5 ready combinations (after the brand modifier, before the subject)
1. **Product shot:** `product-centered close-up shot, overcast soft natural lighting, side lighting revealing texture, 85mm macro, sharp detail on label, muted color tones, Kodak Portra 160, clean background`
2. **Portrait / UGC:** `candid photo, happy expression, 35mm, shot on an iPhone, natural lighting, golden hour, light from behind, everyday life, slightly imperfect framing`
3. **Lifestyle:** `wide-angle shot, person using the product in a sunlit kitchen, golden hour through the window, lighting through glass, warm tones, Kodak Portra 800, cinematic still`
4. **Premium / minimal:** `close-up shot, lighting through a window, shadows on face, dark color tones, muted colors, cinematic still, 85mm, highly detailed`
5. **Dramatic announcement:** `low angle shot, silhouette lighting with side light, volumetric light rays, misty weather, dark blue color tones, CineStill 800, dramatic`

## Quick error list
- The angle at the end of the prompt — the effect is lost.
- An accessory's colour before the product — the colour jumps to the big item (order: `khaki blazer, blue shirt, pink tie`).
- 2+ boosters together — noise.
- Light in one word — no source/direction.
- Fisheye / extreme wide in a product catalogue — the shape distorts.
- A person without an expression — every UGC face the same neutral.
- No grade or no camera/film — the "AI look" stays (realism = angle + grade + camera, all three).

## Sources
Tao Prompts — 53 terms, word order, contradicting pairs, 5 combinations; AI Master, Nano Banana Pro — light in 3 parts (quality + direction + mood), details = lens mm + grain.
