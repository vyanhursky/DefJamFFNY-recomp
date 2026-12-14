# Compiling skinned batches against a retail donor

Workshop and offline authoring tools can call `compile_donor_mesh(template, batches)` from
`setup/fighter_model_compile.py`. Obtain the donor with the existing
`fighter-contract.py export-retail-appearance` command against the player's own dump.
The returned model's `data` is the appearance resource's `model.bin`. Update its SHA-256
in the pack and validate the pack through the usual Workshop or fighter-contract path.

```python
from fighter_assets import unpack
from fighter_elf import Model
from fighter_model_compile import SkinnedBatch, compile_donor_mesh

donor = Model(unpack(exported_model.read_bytes()))
batch = SkinnedBatch((positions, uvs, colors, normals, selectors), strip, palette)
result = compile_donor_mesh(donor, {body_draw: batch, unused_draw: None})
output_model.write_bytes(result.data)
```

Assign each batch to an existing skinned render-mesh index from the donor preview. Missing
indices keep their original geometry. An explicit None draws a degenerate triangle and
retains the original stream and palette. The donor supplies the materials, skeleton and draw
program. Author positions in donor bind space and fit weights and UVs before calling.

All streams are tightly packed little-endian bytes in vertex order. Each vertex has a
float3 position, float2 UV, four color bytes, one native packed 11/11/10 normal, and
a signed 16-bit selector. The triangle strip uses 16-bit indices. Each of up to 40 palette
rows contains three normalized float weights and a float representing the exact integer
`(bone0 << 24) | (bone1 << 16) | (bone2 << 8)`. For palette row i, the selector is
`-96 + 4*i` for rows 0–13 and `-36 + 4*(i-14)` for rows 14–39. Split larger
palettes across donor draws before compilation. Imported animation, rig fitting and material
authoring remain separate steps. Inspect a stock intro and a combat pose for visual acceptance.
