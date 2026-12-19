# Verbatim prompt examples — what worked

Prompts from the source lessons, kept word for word, with what each one shows. Use them as patterns, not as copy.

## 6-part formula (Nano Banana Pro, 1:1) — the full structure
Subject → Action → Environment → Art style → Lighting → Details:
`A woman in her early thirties with shoulder-length brown hair pulled back in a loose ponytail, wearing a yellow polka dot blouse, high-waisted blue jeans, red heels, holding an iced matcha latte, with a fluffy chow chow dog on a leather leash. Standing confidently in front of a house entrance, looking directly at the camera with a relaxed smile. In a sunlit Beverly Hills neighborhood, modern white stucco house with a manicured lawn in the background, palm trees visible on the sides, clear blue sky. Editorial fashion photography, shot in the style of Vogue, vibrant saturated colors, sharp focus with shallow depth of field. Soft afternoon sunlight from camera left, creating natural shadows on the right side of the subject, subtle rim light highlighting hair. Shot on an eighty-five millimeter lens, shallow depth of field, include a white "Love Letters" logo with 10% opacity shadow in the bottom left corner, slight film grain texture for warmth.`

## Brand pack (6 references)
Files: color palette board, logo, moodboard, product photo 1, product photo 2, typography guideline. The prompt says `from the uploaded reference images` + `matching the uploaded color palette exactly`.

## Character consistency (reference = the previous result)
`The same character from the reference image at home on a couch, reading a book, cozy interior with warm lamp lighting, relaxed evening scene, intimate framing`

## Font swap (edit)
`Take this product photo, change the font on the bottle label to Poppins Bold, add a subtle drop shadow to the text with 10% opacity. Keep all other elements identical, including lighting, composition and product positioning.`

## Portrait from scratch
`A confident business executive with salt-and-pepper hair, making direct eye-contact with the camera, in a modern corporate office with floor-to-ceiling windows, shot on 85mm portrait lens on medium format film, dramatic window lighting creating rim light effect`

## Edits (change + keep)
- Portrait enhancement: `Enhance skin texture to appear naturally smooth while maintaining realistic pores and character lines, adjust lighting to create subtle rim lighting effect on hair, brighten eyes slightly for more engagement, maintain authentic facial expression and natural skin tones.`
- Colour grade: `Apply cinematic color grading with warm highlights and cool shadows, enhance golden hour warmth while maintaining natural skin tones, increase contrast slightly`
- Clothing swap (the pose, light and fabric drape stay — check shadows and proportions): `Replace the woman's white top with a black leather jacket, maintaining natural fabric drape and fit, preserve original body proportions and posture, ensure new clothing follows natural light and shadow patterns from original image.`
- Object removal: `Remove the telephone pole from the background while seamlessly filling the area with contextually appropriate scenery, maintain natural lighting and perspective`

## Cinematic terms in action
- The angle first = weight (a hero shot): `low angle shot, full-body shot, photo of a knight in armor, cinematic, muted colors, realistic`
- Golden hour + film + an expression (lifestyle/UGC default): `A happy indian boy, in delhi, wearing a baseball cap, summer golden hour, kodak portra 800`
- 2–3 light terms together (a teaser): `Misty weather, photo of a woman in paris, tourist, 35 mm, silhouette lighting with side light`
- Premium portrait: `close-up portrait, lighting through a window, shadows on face, dark color tones, cinematic still`

## Static ad templates (Futia)
- "Headline" template — the reference opener + camera + frame in one prompt: `Use the attached images as brand reference. Match the exact product colors, typography style, and brand tone precisely. Create: ... headline "[under 10 words]" ... Shot at 50mm f/2.8 from slightly above ... 4:5 aspect ratio.`
- "Stat surround": the product in the centre, 4 stats with curved arrows, a badge, flavour props, "No brand logo", 1:1 — every element's place written out (left side top / right side bottom). With 2 real product photos as references the label came out exactly like the reference.
- The brand DNA file has these sections: Visual System (HEX, type, CTA), Photography Direction, Product Details, Ad Creative Style, **Image Generation Prompt Modifier** (50–75 words, prepended to every prompt).

## From this team's own work (2026-10-10, a reference remake)
Order: remake a "Trend Drops" reference post for the client (idea: relocation, a male entrepreneur). Two drafts, the better one (B: the head enters the white zone, the hand higher) refined as the final with the draft + the original reference attached:
`Use the attached images as reference. Image 1 is the approved draft: keep the same man (identical face, hair, light stubble, cream linen shirt with rolled sleeves), the same pose with the right arm raised and an open upward palm at head height, the same slight knowing smile looking at his palm, and the same environment (clear blue sky with a few small clouds, a line of green trees and low buildings far behind, flat sandy ground, soft daylight from the left). Image 2 shows the target layout: the top 35% of the frame is a plain pure white area with nothing in it, the photo occupies the lower 65%, and the top of the head may slightly overlap into the white area. Render as a high-quality editorial lifestyle photograph, 50mm lens, sharp natural skin texture, accurate warm skin tone, soft natural shadows, no color cast. Strict constraints: the white area must be completely empty; no text, no logos, no icons, no navigation arrows, no pagination dots, no UI chrome anywhere in the image; nothing in the hand; no watermark; no extra fingers; keep all other elements identical to image 1.`
Lesson: in the draft the model copied the reference's carousel dots and arrow → "no navigation arrows, no pagination dots, no UI chrome" is required whenever the reference is a carousel or a screenshot. The Instagram UI (story circles, profile row, the disc in the palm with the logo, arc text) was then drawn in code, not by the model.
