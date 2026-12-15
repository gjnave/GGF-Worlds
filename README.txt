GGF Worlds | Get Going Fast
Windows local video generation with camera-directed turns

Double-click INSTALL.bat in the parent folder and leave it open until it reports
completion. It provisions private Python 3.11, CUDA 12.8 PyTorch and three pinned
model files (22.7 GB total). Allow extra space for the environment, download
cache and your films. A 24 GB RTX 4090 is the target. Long projects also use RAM
for world history. Start with Preview and a one- or two-second turn.

Open RUN.bat to use the app in your browser on this PC. Enter a subject and an
opening scene, pick a camera move, and generate. A saved world keeps the same
framing, subject, look and seed. Change the action or camera for the next turn.
For a two-second diagonal orbit, use "D+Left 2" in Choreograph a camera path.
For a move followed by a hold, use "W 1, idle 1".

Each turn creates a cumulative 24 fps H.264 MP4. Click a turn in the screening
room to watch or download the film through that point. Original turns and their
latents live under worlds/<world id>. Reopening a world after freeing the GPU
rebuilds its memory from the saved latents. This can take longer than continuing
a warm session. The app decodes the complete timeline on each export.

Cancel stops the app-owned worker. A completed turn remains available in the
library. Settings > Release models frees GPU memory. Settings > Stop app shuts
down the local server. If a job fails, see worker.log beside app.py.

For access away from home, open Settings on this PC and enable the public phone
link. Open the complete HTTPS link on your phone. Anyone with that link can use
the app. Disable it to revoke access. The temporary URL changes when enabled
again. Stop app closes the connector too. Cloudflared 2026.10.7 is downloaded
and SHA-256 verified by the installer. It is licensed under Apache 2.0 at
https://github.com/cloudflare/cloudflared.

To use a phone on your trusted Wi-Fi, open Settings on this PC and enable phone
access. Open the private link on the phone. Disable access in Settings to revoke
the link and phone sessions. A physical phone connection depends on your router
and Windows firewall. The PC runs the model and must remain powered on.

Source and licenses
GGF Worlds includes its application source. Comfy core and the ComfyUI-Hy-Nomas
port are GPLv3. See LICENSE, vendor/comfy_core/LICENSE and vendor/NOTICE-port.
The original core revision is recorded in vendor/comfy_core/SOURCE.md.
Hy-Nomas port source: https://github.com/PedroMarinhoDev/ComfyUI-Hy-Nomas
Revision 712614ecf1d57a7159f9ab96b7894152f3195a26.
DCAE-V implementation: https://github.com/Tencent-Hunyuan/Hy-Nomas
Revision 0bd240561567c0245d8ab8695c962337a8ea77fa. See vendor/LICENSE-Tencent.
Models download directly from their pinned repositories in models.json.
The renderer uses the DCAE-V checkpoint distributed with Tencent Hy-Nomas.
The original DCAE-V checkpoint page does not specify separate commercial terms.
Public/member commercial release review remains open for this checkpoint.
