# Next-gen card hair · research notes and roadmap (v0.7)

Goal: **Crimson Desert / Where Winds Meet–class hair realism with game budgets** — cards that keep hair flow, softness and sheen from gameplay distance and scale to many characters on screen.
This note records how AAA productions get there, where Fiber Studio 0.7 stands, and what comes next.

## 1. How the industry does it

### 1.1 Groom first, cards second

- Characters are groomed with strands (guides + interpolated children, clump / curl / frizz / noise), then **converted to hair cards** for gameplay: a card follows a lock or clump, carries its root→tip flow, and the lock's strands are baked into a texture. Unreal's **Hair Card Generator** and custom studio tools (e.g. Larian's *FibR* for Baldur's Gate 3) do exactly this.
- Cards are placed in **layers by clump hierarchy**: dense base cards on the scalp (no skin gaps), mid cards that define the silhouette, thin outer / flyaway cards that break the outline, plus **hairline / baby-hair** cards.
- A real-time strand system is kept only where the budget allows it. Unreal's Groom documentation describes **Groom scalability**: strands for hero close-ups, then generated **cards** for gameplay/distance when strands are not viable; Pearl Abyss (Crimson Desert, BlackSpace engine) runs GPU strand simulation for hero characters, while Where Winds Meet (UE5) pairs high-end lighting/upscaling with LODs. Crowds and NPCs are cards or impostors.

### 1.2 Baked strand data

Card textures are renders of the actual groom, not hand-painted: alpha/coverage, root→tip colour (deeper roots), depth, per-strand random, **normal** (cylindrical strand profile), **flow/tangent** (direction for anisotropic highlights) and clump-scale **AO**. Mipmaps need **coverage-preserving alpha** (alpha-to-coverage or mip-remapped alpha) or cards dissolve into speckle at distance.

### 1.3 Shading

Hair is read mostly from **specular**, not albedo. The common real-time approximation is Kajiya–Kay / Scheuermann **dual-lobe** shading: two specular lobes shifted along the strand tangent (a narrow white primary highlight and a wider tinted secondary lobe), a wrapped diffuse term, root/tip and AO modulation, per-strand random variation and a flow map that rotates the tangent per pixel. Alpha is tested (masked or dithered) with a depth prepass; blending is avoided because of sorting.

### 1.4 Budgets and LODs

- Hero card hairstyle: roughly **20k–60k triangles**; NPCs **5k–15k**; far/crowd LODs can drop to a few hundred cards or billboards.
- LOD chains remove inner layers, reduce card subdivisions, widen clumps and finally swap to impostors. Overdraw (layered alpha cards) is the hidden cost — fewer, narrower, well-placed cards with mip-stable alpha matter more than raw triangle count.

## 2. Fiber Studio 0.7 (this release)

| Area | 0.6.0 | 0.7.0 |
|---|---|---|
| Card textures | 66/62 strands at 2.4‰ thickness (bold, read as wires up close) | **156/144 fine strands at 1.35‰**; 6/5 converging sub-clumps; stronger lock taper and feathering; 64-strand tiling braid band at 2.1‰ |
| Flow & card shape | wide cards, roots at full width, gaps in the crown | **leaf-profile ribbons** (narrow root, full body, tapered tip), smoother curves (more rows), **shingled crown layers**, tucked roots, 5-vertex cross-sections avoided in favour of bulged 3-vertex ribbons for tri budget |
| LODs | single LOD | **LOD0 821 cards / 43,496 tris**, **LOD1 417 / 14,928**, **LOD2 223 / 6,240** — built by the same script (`--lods`) into hidden collections |
| Shading | Principled + AO/tint + anisotropy + light coat | glossier micro-specular range (roughness 0.34→0.07 from the specular map), coat 0.20, stronger hair rim/kicker lights; EEVEE settings made less noisy |
| Evidence | clay+wire vs final | + **`docs/card-wig-lods.png`** LOD chain sheet, regenerated breakdown and renders |
| Game hooks | none | LOD collections, per-card vertex tint, tangent-map anisotropy, masked alpha; builder flags (`--lods`, `--stats`) for pipeline use |

What 0.7.0 still does **not** match from the strand simulation: the finest close-up softness of individual hairs, specular sparkle on stray fibres, and seamless hairline/sideburn transitions. Grazing-angle card edges can still read as thin sheets.

## 3. Gap to Crimson Desert / Where Winds Meet

| Capability | AAA benchmark | Fiber Studio 0.7 | Next step |
|---|---|---|---|
| Near-camera strands | GPU strand/groom for hero | cards only | optional **strand tier** for hero + automatic LOD switch to cards (industry hybrid) |
| Card shading | dual-lobe / Marschner approximation, flow, region masks | Principled anisotropic + coat | dual-lobe module (Cycles node group + UE/Unity material templates) |
| Textures | packed 4K atlases with mip-preserving alpha, strand data | 5 separate 4K sets; coverage-preserving cutout alpha not yet mip-remapped | atlas packing, mip-alpha tool, channel-packed masks |
| LODs | 4+ LODs, impostors, screen-size thresholds | LOD0/1/2 card sets | impostor/billboard, UE/Unity LOD presets |
| Hairline & styling | sculpt/groom-driven, baby hairs, sideburns | procedural fringe/baby cards | hairline generator from scalp mask, styling presets |
| Simulation | GPU springs/bones, wind, collisions | static | card rig + wind/bone weights, engine-side guides |
| Export | UE/Unity native | Blender scene + script | glTF/FBX with KHR anisotropy, atlas + LODs |

## 4. Roadmap

1. **0.8 — Card atlas + dual-lobe shading**  
   Bake 2–4 clumps per atlas (2K/4K), mip-preserving alpha, dual-lobe Kajiya–Kay node group in Cycles and a matching UE/Unity material setup with the same flow/normal/root/AO/tint inputs.
2. **0.8 — Hairline & braid cards**  
   Scalp-mask hairline generator, true braided card geometry (interlaced strips instead of one tiling band), more wisp layers for the silhouette.
3. **0.9 — Export & engine tiers**  
   glTF/FBX export with vertex colours, LOD groups, impostors; UE/Unity sample materials; 1/2/4-card crowd variants.
4. **0.9 — Optional strand tier for hero close-ups**  
   The honest AAA answer: strands for the hero close-up, cards for gameplay/crowds, switched by screen size; Fiber Studio already owns the strand generator and Cycles baker to produce the strand LOD.
5. **1.0 — Crowd validation**  
   Stress scene with dozens of LOD1/LOD2 characters, overdraw/memory report, and a like-for-like reference sheet against Crimson Desert / Where Winds Meet captures.

## 5. References

- Art Heroes, *Hair Cards for Games: The Complete Workflow* — https://artheroes.mrnunez.com/blogs/news/hair-cards-for-games-complete-workflow
- HiMasters, *UE/Unity Hair Performance Guide: Clipping, Overdraw, LOD & Shader Tips* — https://himasters.art/real-time-hair-optimization-clipping-overdraw-lod
- Epic Games, *Groom Scalability and Performance with Unreal Engine* — https://dev.epicgames.com/documentation/unreal-engine/groom-scalability-and-performance-with-unreal-engine
- Epic Games, *Generating Groom Textures in Unreal Engine* — https://dev.epicgames.com/documentation/unreal-engine/generating-groom-textures-in-unreal-engine
- 80.lv / Airship, *Baldur's Gate 3 hair cards in FibR* — https://goairship.uk/case-studies/baldurs-gate-3 · https://80.lv/articles/creating-characters-for-baldur-s-gate-3
- Pearl Abyss, *BlackSpace Engine — GPU-based Cloth and Hair Simulation* (GDC 2025) — https://crimsondesert.pearlabyss.com/en-US/News/Notice/Detail?_boardNo=40
- NVIDIA, *DLSS 5 with 3D-Guided Neural Rendering — Where Winds Meet* — https://www.nvidia.com/en-us/geforce/news/where-winds-meet-dlss-5-3d-guided-neural-rendering-out-now/
- Scheuermann, *Practical Real-Time Hair Rendering and Shading* (Kajiya–Kay dual lobe) and Epic's **Hair Shading Model** documentation.
