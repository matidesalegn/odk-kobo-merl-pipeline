# The walkthrough video

`walkthrough.mp4` is a captioned slideshow made from saved output, charts and report pages of a real run. It is not
a screen recording. Each slide says where its picture comes from.

`make video` builds the MP4 and `docs/images/walkthrough.gif`. It needs ffmpeg.

## Screenshots to add

The machine that built this project could not open a browser on the local server, so there are no screenshots of
ODK Central yet. Two pages of the published Power BI report are already in `docs/images/screens/`.
After `make demo`, take these at 1920 x 1080 and save them in `docs/images/screens/`. The video uses each one that
it finds, in place of the saved output.

| File | What to show |
| --- | --- |
| `form.png` | Central, form **Facility readiness**, **Preview**: the consent question and one page of answers |
| `submission.png` | Central, a submission with the state **Has issues** and the check comment |
| `powerbi-overview.png` | The published Power BI report, first page, once the new layout is published |
