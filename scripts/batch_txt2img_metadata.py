"""
Batch txt2img Metadata Processor - a Forge / A1111 extension.

Drop images (or point at a directory) that carry PNG generation metadata,
override txt2img settings from that metadata on a per-image basis, and
add/remove prompt tags across the whole batch. Lets you re-run old images
through txt2img (with hires fix) instead of img2img.

Ported to modern Forge from:
  https://github.com/thundaga/SD-webui-txt2img-script
Original concept: thundaga. This port keeps the same behaviour while
fixing imports that moved or were removed in current Forge / A1111 (v1.7+).
"""

import re
import pathlib

import gradio as gr
from PIL import Image

import modules.scripts as scripts
from modules import processing, images
from modules.processing import process_images, Processed
from modules.shared import state
import modules.shared as shared

# --- Import shims -----------------------------------------------------------
# parse_generation_parameters moved across versions; run_pnginfo location also
# shifted. Try the modern paths first, then fall back, so the extension loads
# on both current Forge and older A1111 installs.
try:
    from modules.infotext_utils import parse_generation_parameters
except Exception:  # older builds
    from modules.generation_parameters_copypaste import parse_generation_parameters

try:
    from modules.extras import run_pnginfo
except Exception:
    run_pnginfo = None


# --- Type converters --------------------------------------------------------
def int_convert(text):
    return int(float(text))  # tolerate "512.0" style values


def float_convert(text):
    return float(text)


def boolean_convert(text):
    return str(text).strip().lower() == "true"


# --- Setting appliers -------------------------------------------------------
def hires_resize(p, parsed_text):
    """Apply hires upscale / resize values pulled from image metadata."""
    has_scale = 'Hires upscale' in parsed_text
    has_resize = (
        parsed_text.get('Hires resize-1', 0) not in (0, '0', None)
        or parsed_text.get('Hires resize-2', 0) not in (0, '0', None)
    )
    if not (has_scale or has_resize):
        return p

    p.hr_scale = None
    p.hr_resize_x = 0
    p.hr_resize_y = 0
    if 'Hires upscale' in parsed_text:
        p.hr_scale = float(parsed_text['Hires upscale'])
    if 'Hires resize-1' in parsed_text:
        p.hr_resize_x = int(float(parsed_text['Hires resize-1']))
    if 'Hires resize-2' in parsed_text:
        p.hr_resize_y = int(float(parsed_text['Hires resize-2']))
    return p


def override_settings(p, options, parsed_text):
    """Settings that must go through override_settings rather than attributes."""
    if "Checkpoint" in options and 'Model hash' in parsed_text:
        p.override_settings['sd_model_checkpoint'] = parsed_text['Model hash']
    if "Clip Skip" in options and 'Clip skip' in parsed_text:
        p.override_settings['CLIP_stop_at_last_layers'] = int(float(parsed_text['Clip skip']))
    return p


def width_height(p, parsed_text):
    if 'Size-1' in parsed_text:
        p.width = int(float(parsed_text['Size-1']))
    if 'Size-2' in parsed_text:
        p.height = int(float(parsed_text['Size-2']))
    return p


def prompt_modifications(parsed_text, front_tags, back_tags, remove_tags, tag_limit):
    """Add front/back tags and strip unwanted tags from the metadata prompt."""
    prompt = parsed_text.get('Prompt', '')
    tag_count = 1 if tag_limit else 0

    if remove_tags:
        remove_tags = remove_tags.strip("\n")
        tags = [x.strip() for x in remove_tags.split(',') if x.strip()]
        text = prompt
        for tag in tags:
            text = re.sub(r"<" + re.escape(re.sub(r"[<>]", '', tag)) + ">", '', text, count=tag_count)
            text = re.sub(r"\(\(" + re.escape(tag) + r"\)\)|\(" + re.escape(tag) + r":.*?\)|<" + re.escape(tag) + r":.*?>|<" + re.escape(tag) + r">", "", text, count=tag_count)
            text = re.sub(r'\([^\(]*(%s)\S*\)' % re.escape(tag), '', text, count=tag_count)
            text = re.sub(r'\[[^\[]*(%s)\S*\]' % re.escape(tag), '', text, count=tag_count)
            text = re.sub(r'<[^<]*(%s)\S*>' % re.escape(tag), '', text, count=tag_count)
            text = re.sub(r'\b' + re.escape(tag) + r'\b', '', text, count=tag_count)

        # collapse repeated commas
        text = re.sub(r'(,\s){2,}', ', ', text)
        text = text.strip("\n")
        if text.split(',')[0].strip() == '':
            text = text.replace(",", '', 1)
        prompt = text.strip().strip(',').strip()

    if front_tags:
        if not front_tags.endswith((' ', ',')):
            front_tags += ','
        prompt = front_tags + prompt

    if back_tags:
        if not back_tags.startswith((' ', ',')):
            back_tags = ',' + back_tags
        prompt = prompt + back_tags

    return prompt


# --- File parsing -----------------------------------------------------------
def _read_metadata_text(file_path):
    """Return the generation-parameters text from a .txt or image file, or None."""
    ext = pathlib.Path(file_path).suffix.lower()
    if ext == ".txt":
        with open(file_path, "r", encoding="utf-8") as fh:
            return fh.read()

    # image file: pull the parameters chunk
    try:
        img = Image.open(file_path)
    except Exception:
        return None

    # PNG parameters live in img.info; fall back to run_pnginfo if present
    text = img.info.get("parameters")
    if not text and run_pnginfo is not None:
        try:
            text = run_pnginfo(img)[1]
        except Exception:
            text = None
    return text


def build_file_list(file, tab_index, file_list):
    """Parse one file's metadata into the batch list."""
    file = file.name if (tab_index == 0 and hasattr(file, "name")) else file
    filename = pathlib.Path(file).stem

    text = _read_metadata_text(file)
    if text:
        parsed_text = parse_generation_parameters(text)
        parsed_text["filename"] = filename
        file_list.append(parsed_text)
    return file_list


# option name -> (metadata key, processing attribute, handler)
prompt_options = {
    "Checkpoint":                      ("Model hash", None, override_settings),
    "Prompt":                          ("Prompt", "prompt", prompt_modifications),
    "Negative Prompt":                 ("Negative prompt", "negative_prompt", None),
    "Seed":                            ("Seed", "seed", int_convert),
    "Variation Seed":                  ("Variation seed", "subseed", int_convert),
    "Variation Seed Strength":         ("Variation seed strength", "subseed_strength", float_convert),
    "Sampler":                         ("Sampler", "sampler_name", None),
    "Steps":                           ("Steps", "steps", int_convert),
    "CFG scale":                       ("CFG scale", "cfg_scale", float_convert),
    "Width and Height":                (None, None, width_height),
    "Upscaler":                        ("Hires upscaler", "hr_upscaler", None),
    "Denoising Strength":              ("Denoising strength", "denoising_strength", float_convert),
    "Hires Scale or Width and Height": (None, None, hires_resize),
    "Clip Skip":                       ("Clip skip", None, override_settings),
    "Face restoration":                ("Face restoration", "restore_faces", boolean_convert),
}


class Script(scripts.Script):

    def title(self):
        return "Batch txt2img Metadata Processor"

    def show(self, is_img2img):
        return not is_img2img

    def ui(self, is_img2img):
        tab_index = gr.State(value=0)
        filename_format_choices = [
            "Exact same filename as Input file",
            "Same filename as Input file but with extra digits",
            "Standard - Simple digits",
        ]
        filename_format_info = (
            'The "Exact same filename" option may overwrite files if the input '
            'directory contains multiple files with the same name.'
        )

        with gr.Row(equal_height=False, variant='compact'):
            with gr.Column(variant='compact'):
                with gr.Tabs(elem_id="batch_txt2img_mode"):
                    with gr.TabItem('Batch Process', elem_id="batch_txt2img_upload_tab") as tab_batch:
                        upload_files = gr.File(
                            label="Drop images / .txt files to process",
                            file_count="multiple",
                            interactive=True,
                            type="filepath",
                            elem_id=self.elem_id("files"),
                        )
                    with gr.TabItem('Batch from Directory', elem_id="batch_txt2img_dir_tab") as tab_batch_dir:
                        input_dir = gr.Textbox(
                            label="Input directory",
                            placeholder="Path to a folder of images/.txt files",
                            elem_id="batch_txt2img_input_dir",
                            **getattr(shared, "hide_dirs", {}),
                        )
                        output_dir = gr.Textbox(
                            label="Output directory",
                            placeholder="Leave blank to use the default output path",
                            elem_id="batch_txt2img_output_dir",
                            **getattr(shared, "hide_dirs", {}),
                        )
                        filename_format = gr.Dropdown(
                            label="Output filename format",
                            choices=filename_format_choices,
                            value="Standard - Simple digits",
                            info=filename_format_info,
                            interactive=True,
                            elem_id="batch_txt2img_filename_type",
                        )

                options = gr.Dropdown(
                    list(prompt_options.keys()),
                    label="Assign from input image",
                    info="Selected settings come from each image's metadata; the rest use the UI values.",
                    multiselect=True,
                )

                gr.HTML('<p style="margin-bottom:0.75em">Optional tags to add/remove on every processed image.</p>')
                tag_limit = gr.Checkbox(False, label="Limit removal to the first occurrence of each tag")
                remove_tags = gr.Textbox(label="Tags to remove", placeholder="tag one, tag two, <lora:name:1>")
                front_tags = gr.Textbox(label="Tags to add at the front")
                back_tags = gr.Textbox(label="Tags to add at the end")

        tab_batch.select(fn=lambda: 0, inputs=[], outputs=[tab_index])
        tab_batch_dir.select(fn=lambda: 1, inputs=[], outputs=[tab_index])

        return [tab_index, upload_files, front_tags, back_tags, remove_tags,
                tag_limit, input_dir, output_dir, filename_format, options]

    def run(self, p, tab_index, upload_files, front_tags, back_tags, remove_tags,
            tag_limit, input_dir, output_dir, filename_format, options):

        image_batch = []

        if tab_index == 0:
            if not upload_files:
                raise ValueError("No files uploaded. Drop some images or .txt files first.")
            for file in upload_files:
                image_batch = build_file_list(file, tab_index, image_batch)
        elif tab_index == 1:
            assert not shared.cmd_opts.hide_ui_dir_config, \
                '--hide-ui-dir-config must be disabled to use directory mode'
            assert input_dir, 'Input directory not selected'
            for file in shared.listfiles(input_dir):
                image_batch = build_file_list(file, tab_index, image_batch)

        if not image_batch:
            raise ValueError("No usable generation metadata found in the provided files.")

        if tab_index == 1 and output_dir:
            p.do_not_save_samples = True

        state.job_count = len(image_batch)

        images_list, all_prompts, infotexts = [], [], []
        METADATA, ATTR, FUNC = 0, 1, 2

        for parsed_text in image_batch:
            state.job = f"{state.job_no + 1} out of {state.job_count}"

            for option, spec in prompt_options.items():
                if option == "Prompt":
                    if option in options and spec[METADATA] in parsed_text:
                        setattr(p, spec[ATTR],
                                spec[FUNC](parsed_text, front_tags, back_tags, remove_tags, tag_limit))
                elif option in ("Width and Height", "Hires Scale or Width and Height"):
                    if option in options:
                        p = spec[FUNC](p, parsed_text)
                elif option in ("Checkpoint", "Clip Skip"):
                    p = spec[FUNC](p, options, parsed_text)
                else:
                    if option in options and spec[METADATA] in parsed_text:
                        value = parsed_text[spec[METADATA]]
                        setattr(p, spec[ATTR], spec[FUNC](value) if spec[FUNC] else value)

            proc = process_images(p)

            # reset per-image hires state so it doesn't leak into the next image
            p.hr_prompt = ""
            p.hr_negative_prompt = ""
            p.extra_generation_params = {}
            p.seed = None
            p.subseed = None

            if tab_index == 1 and output_dir:
                if filename_format == "Exact same filename as Input file":
                    basename, forced_filename = "", parsed_text["filename"]
                elif filename_format == "Same filename as Input file but with extra digits":
                    basename, forced_filename = parsed_text["filename"], None
                else:
                    basename, forced_filename = "", None

                for processed_image in proc.images:
                    images.save_image(
                        image=processed_image,
                        path=output_dir,
                        extension=shared.opts.samples_format,
                        basename=basename,
                        forced_filename=forced_filename,
                        existing_info=getattr(processed_image, "info", None),
                    )

            images_list += proc.images
            all_prompts += proc.all_prompts
            infotexts += proc.infotexts

        processing.fix_seed(p)
        return Processed(p, images_list, p.seed, "", all_prompts=all_prompts, infotexts=infotexts)
