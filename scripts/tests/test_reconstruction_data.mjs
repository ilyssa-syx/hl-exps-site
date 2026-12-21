import test from "node:test";
import assert from "node:assert/strict";
import { loadReconstruction } from "../../src/reconstruction-data.js";

test("vertex colors and texture coordinates load into separate attributes", async (t) => {
  const manifest = "https://example.test/data/reconstruction.json?v=abc";
  const hand = { vertices: "hv", faces: "hf" };
  const object = { vertices: "ov", faces: "of", poses: "poses" };
  t.mock.method(globalThis, "fetch", async url => {
    if (url === manifest) return { ok: true, url, json: async () => ({ hand, object }) };
    assert.equal(url.search, "?v=abc");
    return { ok: true, arrayBuffer: async () => new Float32Array(url.pathname.endsWith("rgb") ? 3 : 2).buffer };
  });
  object.colors = "rgb";
  const colored = await loadReconstruction(manifest);
  assert.equal(colored.objectColors.length, 3);
  assert.equal(colored.objectUv, null);
  delete object.colors;
  object.texture = { uv: "uv", image: "image.png" };
  const textured = await loadReconstruction(manifest);
  assert.equal(textured.objectColors, null);
  assert.equal(textured.objectUv.length, 2);
  assert.equal(textured.objectTextureUrl, "https://example.test/data/image.png?v=abc");
});
