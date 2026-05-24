# Batch txt2img Metadata Processor — Forge Extension

A Forge / A1111 WebUI extension that batch-processes images through the
**txt2img** pipeline using the generation metadata embedded in them.

Drop in a folder (or a pile of uploads) of previously generated images, and
this re-runs them through txt2img — optionally overriding settings from each
image's own metadata, and adding or stripping prompt tags across the whole
batch. The point: it lets you re-roll old images with **hires fix** instead of
being forced into img2img upscaling.

This is a Forge-packaged extension port of
[thundaga/SD-webui-txt2img-script](https://github.com/thundaga/SD-webui-txt2img-script).
Original concept and logic by **thundaga**. This version is repackaged as a
proper installable extension and updated for imports that moved or were removed
in modern Forge / A1111 (v1.7+).

---

## Features

- **Two input modes**: drag-and-drop multiple files, or point at a directory.
- **Reads PNG metadata** (the `parameters` chunk) and `.txt` parameter files.
- **Selective override** — choose which settings come from each image's
  metadata; everything else uses the current txt2img UI values.
  Supported: Checkpoint, Prompt, Negative Prompt, Seed, Variation Seed (+
  strength), Sampler, Steps, CFG scale, Width/Height, Hires upscaler, Denoising
  strength, Hires scale/resize, Clip Skip, Face restoration.
- **Batch prompt editing** — add tags to the front or back of every prompt, or
  remove unwanted tags (including LoRA tags like `<lora:name:1>`).
- **Filename control** in directory mode (keep original names, append digits,
  or simple numbering).

### Hires fix and ADetailer
- **Hires fix** is part of the core txt2img pipeline, so it always applies —
  either from the txt2img UI settings, or per-image if you select the hires
  options under "Assign from input image".
- **ADetailer** is a separate "always-on" extension that hooks into the
  txt2img generation pipeline. This extension does not bundle or manage
  ADetailer. If ADetailer is installed and enabled in the txt2img tab, it may
  apply to batch-generated images automatically; if you need guaranteed
  ADetailer behaviour, run the generated images through an **img2img batch**
  with ADetailer as a separate pass — that is its fully supported workflow.

---

## Installation

### Option A — Extensions tab (recommended)
1. In Forge, open **Extensions → Install from URL**.
2. Paste the repository URL of this extension and click **Install**.
3. Go to **Extensions → Installed** and click **Apply and restart UI**.

### Option B — Manual
1. Copy the whole `sd-forge-batch-txt2img` folder into your
   `webui/extensions/` directory.
2. Fully restart Forge (not just a UI reload).

After restart, the script appears in the **txt2img** tab under the **Script**
dropdown as **"Batch txt2img Metadata Processor"**.

---

## Usage

1. Open the **txt2img** tab.
2. Set your baseline generation settings as usual (sampler, steps, hires fix,
   etc.). These are the defaults for anything you do *not* override.
3. In the **Script** dropdown, pick **Batch txt2img Metadata Processor**.
4. Choose an input mode:
   - **Batch Process** — drop image/`.txt` files into the upload box.
   - **Batch from Directory** — type an input directory path. Optionally set an
     output directory and a filename format.
5. In **Assign from input image**, select which settings should be pulled from
   each image's metadata. Unselected settings use the txt2img UI values.
6. (Optional) Use **Tags to add/remove** to edit prompts across the batch.
7. Click **Generate**.

### Notes
- **Directory mode** requires that Forge was *not* started with
  `--hide-ui-dir-config`.
- **Checkpoint override** matches by model hash from the metadata; the
  corresponding model must be installed locally.
- If an output directory is set in directory mode, images are saved there and
  the default save is skipped.
- Files with no readable generation metadata are silently skipped.

---

## Compatibility

- Built for **Stable Diffusion WebUI Forge** (current builds).
- Also works on **AUTOMATIC1111 WebUI v1.7+** thanks to fallback imports.
- Pure Python + Gradio; no extra dependencies beyond what the WebUI ships.

---

## Credits & License

- Original script: [thundaga/SD-webui-txt2img-script](https://github.com/thundaga/SD-webui-txt2img-script)
- Forge extension port: updated imports, packaging, and robustness fixes.

Refer to the original repository for its licensing terms; this port is
provided under the same terms as the original work.
