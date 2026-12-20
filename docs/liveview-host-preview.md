# D3300 host Live View preview

The host preview applies the existing 95% exposure zebras, green focus peaking, and luma histogram to a decoded grayscale image. It runs offline, without a camera or firmware. This is a single-frame tool, not a live USB adapter or an on-camera overlay.

```sh
make build/d3300_liveview_preview
ffmpeg -i preview.jpg -frames:v 1 -pix_fmt gray -c:v pgm frame.pgm
./build/d3300_liveview_preview < frame.pgm > preview.ppm
```

For a locally connected camera, [gPhoto2 lists the D3300 as supporting Live View](https://gphoto.sourceforge.io/proj/libgphoto2/support.php). The optional capture pipeline below uses the [gPhoto2 preview command](https://gphoto.sourceforge.io/doc/manual/ref-gphoto2-cli.html); it has not been tested on physical hardware here.

```sh
gphoto2 --quiet --capture-preview --stdout |
  ffmpeg -i pipe:0 -frames:v 1 -pix_fmt gray -c:v pgm frame.pgm
```

The optional `--no-overlays` flag emits the grayscale baseline in the same format. Input is exactly one binary Netpbm P5 frame, maxval 255, with one whitespace byte before the raster and dimensions up to 4096×4096. Output is a binary RGB Netpbm P6 image. The histogram is omitted on frames too small for it. Exposure and focus cues describe the decoded preview, not raw sensor data.

`make test` exercises the CLI with synthetic frames. A real D3300 preview capture and USB transport remain unverified.
