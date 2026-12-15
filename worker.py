"""GGF Worlds inference process. One live world, durable per-turn latents."""
import json
import os
import sys
import traceback
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "vendor/comfy_core"), str(ROOT / "vendor")]
WIRE = sys.stdout
sys.stdout = sys.stderr
os.environ.setdefault("TRITON_CACHE_DIR", str(ROOT / "cache/triton"))
os.environ.setdefault("TORCHINDUCTOR_CACHE_DIR", str(ROOT / "cache/inductor"))


def emit(**data):
    print(json.dumps(data), file=WIRE, flush=True)


def stamp(seconds):
    return f"{int(seconds // 60):02d}:{seconds % 60:06.3f}"


def script_for(project, shots):
    segments = []
    elapsed = 0
    for index, shot in enumerate(shots):
        start = elapsed
        elapsed += shot["frames"] / 24
        change = shot["description"].strip().rstrip(".")
        segment = {"start_time": stamp(start), "end_time": stamp(elapsed)}
        if index == 0:
            segment["visual_description_long"] = project["scene"]
        else:
            segment["description_change"] = "Compared to the previous segment, " + (change or "the scene remains unchanged") + "."
        if shot["action"]:
            segment["contained_actions"] = [dict(start_time=stamp(start), end_time=stamp(elapsed),
                action_description="<Action1><|Subject1|> " + shot["action"].rstrip(".") + "</Action1>.")]
        segments.append(segment)
    return {"perspective_view": project["view"], "Style": project["style"],
            "subject_list": [{"subject_id": "<|Subject1|>", "display_name": project["subject"],
                              "subject_attribute": project["subject"]}], "segments": segments}


class Engine:
    def __init__(self):
        import torch
        import comfy.sd
        from autoencoder_dcae_v import AutoencoderDCAEV
        from hy_nomas.loader import load_dit
        files = [ROOT / "models" / Path(f["path"]).name for f in json.loads((ROOT / "models.json").read_text())]
        if not all(f.is_file() for f in files):
            raise RuntimeError("Complete INSTALL.bat to download and verify the models.")
        emit(stage="Loading world model")
        self.model = load_dit(str(files[0]), matmul="int8")
        emit(stage="Loading text encoder")
        self.clip = comfy.sd.load_clip(ckpt_paths=[str(files[2])], embedding_directory=[],
                                      clip_type=comfy.sd.CLIPType.QWEN_IMAGE)
        emit(stage="Loading DCAE-V decoder")
        self.decoder = AutoencoderDCAEV.from_checkpoint(str(files[1]))
        self.world = None
        self.project_id = None
        self.count = 0

    def render(self, req):
        import av
        import torch
        import comfy.sample
        import comfy.model_management as mm
        from hy_nomas import session, camera
        from safetensors.torch import load_file, save_file
        p, shot = req["project"], req["shot"]
        folder = ROOT / "worlds" / p["id"]
        prior = p["shots"]
        shots = prior + [shot]
        script = session.Script(json.dumps(script_for(p, shots)))
        if self.project_id != p["id"] or self.count != len(prior):
            self.world, self.count, self.project_id = None, 0, p["id"]
        for i in range(self.count, len(shots)):
            s = shots[i]
            emit(stage=f"Preparing turn {i + 1}")
            cam = camera.CameraPath(camera.simulate_keys(camera.parse_timeline(s["camera"]))) if s["camera"] else None
            positive, latent = session.segment_conditioning(self.clip, script, i, p["width"], p["height"], self.world, cam)
            seed = p["seed"] + i
            if i < len(prior):
                samples = load_file(str(folder / s["latent"]))["samples"]
            else:
                noise = comfy.sample.prepare_noise(latent["samples"], seed)
                def progress(step, x0, x, steps):
                    emit(stage=f"Sampling turn {i+1} · {step+1}/{steps}")
                samples = comfy.sample.sample(self.model, noise, 8, 1., "euler", "simple", positive, positive,
                                              latent["samples"], seed=seed, callback=progress, disable_pbar=True)
            emit(stage="Remembering the scene")
            self.world = session.extend_world(self.model, positive, {"samples": samples}, seed=seed)
            self.count += 1
        token = f"turn-{len(shots):03d}-{uuid.uuid4().hex[:8]}"
        save_file({"samples": samples.cpu().contiguous()}, str(folder / (token + ".safetensors")))
        emit(stage="Decoding and exporting MP4")
        mm.unload_all_models()
        mm.soft_empty_cache()
        self.decoder.model.decoder.to("cuda")
        try:
            decoder = self.decoder.create_streaming_decode_session()
            with av.open(str(folder / (token + ".mp4")), "w") as movie:
                stream = movie.add_stream("libx264", rate=24)
                stream.width, stream.height, stream.pix_fmt = p["width"], p["height"], "yuv420p"
                stream.options = {"crf":"18","preset":"veryfast"}
                encoded = 0
                def encode(tile):
                    nonlocal encoded
                    pixels = ((tile[0].clamp(-1, 1).float() + 1) * 127.5).round().byte().permute(1,2,3,0).cpu().numpy()
                    for frame in pixels:
                        for packet in stream.encode(av.VideoFrame.from_ndarray(frame, format="rgb24")):
                            movie.mux(packet)
                    encoded += len(pixels)
                    emit(stage=f"Exporting frame {encoded} of {sum(s['frames'] for s in shots)}")
                z = self.world.full_latent()
                for chunk in z.split(10, dim=2):
                    decoder.push(chunk.to("cuda", torch.bfloat16), encode)
                decoder.finish(encode)
                for packet in stream.encode(): movie.mux(packet)
        finally:
            self.decoder.model.decoder.to("cpu")
        return dict(latent=token + ".safetensors", video=token + ".mp4")


if __name__ == "__main__":
    engine = None
    for line in sys.stdin:
        try:
            import torch
            with torch.no_grad():
                if engine is None: engine = Engine()
                result = engine.render(json.loads(line))
            emit(done=result)
        except Exception as exc:
            traceback.print_exc()
            emit(error=str(exc) or type(exc).__name__)
            break
