VE film renderer

1. Extract the whole ZIP.
2. Optional: put your narration (narration.mp3, wav, m4a or ogg) next to run_render.bat.
3. Double-click run_render.bat.
   4 = Draft (quick check, default the first time), 3 = Turbo, 1 = Fast, 2 = Final.

Blender 3.4 or newer is used if found (5.2 LTS or 4.5 LTS recommended); otherwise you can drag
blender.exe onto the window, or let it download a portable copy (about 400 MB, one time).

Results: output\<film>\<film>_<mode>.mp4, the .blend and .fbx in output\<film>\studio.
Closing the window is safe: the next run offers to resume. Nothing is deleted automatically.
Changing only text or narration re-encodes without rendering again.
