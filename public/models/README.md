# JalSaathi GLB model

The existing Blender export is stored at `frontend/public/models/jalrakshak_avatar.glb`. The root Vite app's `predev` and `prebuild` script copies this one asset to `public/models/jalrakshak_avatar.glb`, served at `/models/jalrakshak_avatar.glb`. Do not relocate or replace the source asset. The supplied clips are `Idle`, `Nod`, and `Talk`; Talk is a general animation and is not audio-driven lip synchronization.

Optional animation clips are recognized by name:

- Idle: a clip containing `idle`, `stand`, or `rest`.
- Talking: a clip containing `talk` or `speak`.
- Hand gesture: a clip containing `gesture`, `wave`, or `hand`.
- Facial speech: mesh morph targets containing `mouthOpen`, `jawOpen`, or `viseme_aa` are animated while speech synthesis is active.

The model is scaled to a nominal 1.35 and positioned with its origin at the character's feet. Adjust the scale/position in `src/components/assistant/JalSaathiAssistant.tsx` if the exported model uses a different origin or unit scale. If a named clip or blendshape is absent, the assistant skips that animation.
