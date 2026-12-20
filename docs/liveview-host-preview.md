# D3300 host Live View preview

The host preview applies the existing 95% exposure zebras, green focus peaking, and luma histogram to a decoded grayscale image. It runs offline, without a camera or firmware. This is a single-frame tool, not a streaming or on-camera overlay.

```sh
make build/d3300_liveview_preview
ffmpeg -i preview.jpg -frames:v 1 -pix_fmt gray -c:v pgm frame.pgm
./build/d3300_liveview_preview < frame.pgm > preview.ppm
```

For a locally connected camera, [gPhoto2 lists the D3300 as supporting Live View](https://gphoto.sourceforge.io/proj/libgphoto2/support.php). To opt into one local capture, use the wrapper below. It runs only [the documented gPhoto2 preview command](https://gphoto.sourceforge.io/doc/manual/ref-gphoto2-cli.html), followed by FFmpeg and the offline renderer. It has not been tested on physical hardware here.

```sh
python3 tools/capture_liveview_preview.py --capture preview.ppm
```

You need local `gphoto2` and `ffmpeg` on PATH. The wrapper aborts on a capture, decode or render error, leaving any existing output unchanged. It does not record, change settings, or transfer files from the camera card.

The offline command's optional `--no-overlays` flag emits the grayscale baseline in the same format. Input is exactly one binary Netpbm P5 frame, maxval 255, with one whitespace byte before the raster and dimensions up to 4096×4096. Output is a binary RGB Netpbm P6 image. The histogram is omitted on frames too small for it. Exposure and focus cues describe the decoded preview, not raw sensor data.

`make test` exercises the CLI with synthetic frames. A real D3300 preview capture and USB transport remain unverified.

## Offline moving preview

Generate a silent H.264 MP4 with photo-assist overlays from the first 15 seconds of a local clip (640×360 with letterboxing, 12 frames/s). This is an offline comparison tool, not a real-time throughput measurement.

```sh
make build/d3300_liveview_preview
python3 tools/render_liveview_clip.py input.mp4 overlay.mp4
```

FFmpeg must provide the `libx264` encoder. The input file is only read locally, audio is omitted, and the destination is replaced only once all stages succeed. Resolution and sampling are fixed to keep preview work bounded.
