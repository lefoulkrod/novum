# The music sample from the website

Not part of novum and not for main. It is an app in the format of `core/help/apps.md`, with the layout and look of the picture.

| | |
|---|---|
| `Music` | The app. Goes in `/home/agent/apps` |
| `layout.json`, `look.json` | Go in `/home/agent`. They put the windows as in the picture, close Chat and History, and pick Plum |

## Works

- **Beat:** click a square to turn it on or off. It is saved in `data/beat.json`. Play and Stop play the pattern, with sounds that the browser makes.
- **Keys:** a click on a key plays its note.
- **All data:** change `data/beat.json` or `data/song.json` and the window shows it within about a second. So the agent can write a song or a beat.

## Only for show

- **Keys:** D minor is always lit, whatever is in the song. The computer's keyboard does not play it.
- **Song:** you can only read it. The chords do not play and cannot be clicked.
- **Beat:** the 96 is only text. Change `bpm` in the file, then press Stop and Play. Snare is one noise, and hi-hat, clap and shaker sound the same. Bass plays one note.
- Nothing records, exports or plays the song as a whole, and the three windows do not know about each other.
- For the picture, a scripted model wrote these files in one step. No real model made them.
