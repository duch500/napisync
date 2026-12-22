"""Functions inherited from Subarr that Napisync ships switched off.

They are constants on purpose, not settings: nothing in the web UI, the API or the queue can turn them on. The code
stays so that upstream changes keep merging; the inherited tests switch them on to keep covering it.
"""

REMOVE_TRACKS = False   # removing subtitle tracks from videos and subtitle files in other languages
GENERATE = False        # making subtitles with Whisper (sync checks still use Whisper)
DUBBARR = False         # talking to the sister app Dubbarr
