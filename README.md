# cine

Type a scene, get a film. `cine` turns short scene code into a finished video with 3D characters, skeletal animation, facial expressions, spoken dialogue with lip sync, sets, props, cameras, lighting, physics, effects, music and sound. It runs headless on Blender and FFmpeg, with the same files on Windows and Linux.

```
cast maya = girl age=12 topcolor=mustard
cast theo = boy age=12 haircolor=ginger
scene kitchen morning
set maya sit1
set theo door face=maya
shot wide maya theo move=push
maya (smile): I saved you the last cookie.
theo walk maya
shot cu maya
maya (smug): Well. I licked it first.
```

## Install

| | Windows | Linux |
|---|---|---|
| Install | double-click `install.bat` | `./install.sh` |
| Paste scene code | double-click `cine.bat` | `./cine.sh` |
| Render a file | drop it on `cine.bat`, or `cine render film.cine` | `./cine.sh render film.cine` |

The installer puts a private Python and Blender in this folder. You do not need to install either one, and nothing is changed elsewhere. The first film also downloads the characters, voices and textures it uses. Allow about 3 GB of disk space.

## Commands

Write `cine` on Windows and `./cine.sh` on Linux.

| Command | What it does |
|---|---|
| `cine` | Waits for pasted scene code. Finish with a line that says `go`. |
| `cine board film.cine` | Storyboard: one picture per shot. The quickest way to check a film. `--frames 3` shows the start, middle and end of each shot. |
| `cine preview film.cine` | Small, rough video with full sound. |
| `cine render film.cine` | The real thing, at a quality chosen for your computer. |
| `cine check film.cine` | Checks the code and lists the shots, without rendering. |
| `cine doctor` | Shows your hardware and the settings picked for it. |
| `cine list` | Every set, mark, move, mood, prop, effect and sound you can name. |
| `cine import script.fountain -o folder` | Turns a screenplay into draft scene code, one file per scene. |
| `cine join a.mp4 b.mp4 -o film.mp4` | Joins finished parts without re-encoding. |
| `cine clean` | Deletes work files. Add `--all` to drop cached characters and sets too. |

Useful options for `render`: `-q draft|preview|low|medium|rtx|high|ultra`, `--res 1920x1080`, `--fps 24`, `--samples 64`, `--shots 3-7`, `--device cpu`, `--workers 2`, `--engine eevee`, `--encoder cpu`, `-o name.mp4`.

**Stop whenever you like.** Press Ctrl+C or switch the computer off, then run the same command again. Finished frames are kept, and only shots whose code changed are rendered again.

## Scene code

One statement per line. `#` starts a comment and `;;` separates statements on one line. Distances are metres, `x` runs to the right and `y` runs away from the camera.

### Setting up

```
movie "Title" fps=24 res=1920x1080 quality=high
cast maya = girl age=12 hair=braids haircolor=black skin=tan topcolor=mustard glasses=round voice=af_bella
scene gym day "The science fair"
set maya tA face=theo mood=nervous arms=crossed
set theo 1.2,0 face=maya
prop volcano volcano at=tableA
extras 12 area=-6,3,6,5 face=front
light level=1.2 color=orange
music tense vol=.7
```

- **cast** kinds: `girl boy teen_girl teen_boy woman man oldwoman oldman`. Anything after the kind overrides it.
- **scene** takes a set, a time (`morning day evening dusk night dawn overcast`) and set options. `keep=1` carries everyone over from the last scene.
- **set** places people between shots. Give a position (`x,y`), a named mark, a seat, or a name plus an offset (`table+0.5,0`).
- **prop** kinds are listed by `cine list props`. `ph:NAME` uses any [Poly Haven](https://polyhaven.com/models) model and `file:model.glb` uses your own.

### Living people

Everyone breathes, shifts their weight, glances about, fidgets and nods along to whoever is speaking. Bodies have mass: they lean into a run, rock when they stop, give at the knees on landing, and their arms and loose hair swing. Things that hit someone make them flinch.

- `set maya sit1 idle=0` keeps someone perfectly still; `idle=2` makes them restless. Fear, anger and tears add trembling by themselves.
- `cast theo = boy freckles=.6 blush=1.2`, and `stubble=.8` for a man, change the skin.
- `scene street night wet=yes` soaks the ground and leaves puddles that mirror the lights. `fx rain` does this by itself; `wet=no` prevents it.

### Shots

```
shot SIZE who... option=value
```

Sizes: `xwide wide full mls ms mcu cu ecu two group ots pov insert top`. `ots theo maya` films Theo over Maya's shoulder. The camera picks an angle that keeps faces visible, stays inside the room and avoids obstacles.

| Option | Values |
|---|---|
| `move` | `push pull orbit track crane rise pan tilt zoom dolly handheld locked`, joined with `+` |
| `side` | `left right profile back` |
| `angle height lens size f roll amount` | fine control |
| `at=x,y,z look=NAME` | place the camera yourself |
| `dur` | fixed length in seconds; otherwise the shot lasts as long as its content |
| `look` in `scene`, or `grade` | `warm cool memory bleak dream noir` |

### Action and timing

```
maya (angry): You broke it!          # dialogue, with a mood
theo (whisper, vo): I know.          # vo = voice-over, also: overlap, phone, radio
theo walk door                       # walk run sneak sprint, to a mark, person or x,y
maya point volcano ;; theo nod
theo take mug ;; theo give mug to maya
ball drop                            # physics: it bounces off people and knocks things over
ball throw vel=5,0,2                 # metres per second: right, away, up
fx eruption at=volcano
sfx bell
wait 1.5
title "Three years earlier" style=card dur=3
fade out 1
```

Lines of dialogue follow each other. Actions start together with whatever comes next. Put ` !` at the end to wait for one to finish, `@2` in front to start it 2 seconds into the shot, or `@+0.5` to start it half a second from now.

To use a recorded voice, write `maya: The words. [audio=line1.wav]`. The lips follow the recording.

### Reuse

```
include cast.cine
define meet
shot two $a $b move=push
end
use meet a=maya b=theo
```

## Speed

Shots render in parallel. `cine` starts one Blender process, measures the memory it uses, and adds more only while RAM and graphics memory allow. If the graphics card runs out of memory, the render carries on with the processor. Video encoding uses NVENC, Quick Sync, AMF, VA-API or VideoToolbox when they work.

A graphics card makes a very large difference. On a processor alone, use `preview` or `low`.

Every picture is ray traced: reflections, soft shadows, light bouncing off walls, light under the skin, single strands of hair. `-q rtx` is made for graphics cards with ray-tracing hardware (NVIDIA RTX through OptiX, AMD, Intel Arc and Apple have their own) and is chosen by itself on RTX cards: 1080p with all reflections and fewer samples than `high`.

## Good to know

- Characters have real strands of hair, pores and wet eyes, but up close they still look computer-generated. Clothes follow the body and do not flap. Voices are synthetic.
- `prop clock timeclock time=11:51 at=0,2,2.3` hangs a wall clock that shows the time you give it.
- Add `held=yes` to `reach` or `touch` when the hand is already there as the shot begins, so cuts match.
- `import` gives you a rough cut: people stand, turn and talk with sensible camera angles. Descriptions of action are left as comments for you to stage. Put `# hand-made` in a scene file once you have staged it yourself, and importing the screenplay again will leave that file alone. Try it with `examples/lemonade.fountain`.
- Set `CINE_HOME` to keep downloads and caches on another drive, and `CINE_BLENDER` to use your own Blender (4.2 or newer).

## Licences

The code here is under the Mozilla Public License 2.0. These parts are downloaded when needed and are not included in this repository:

- [Blender](https://www.blender.org) and the [MPFB](https://static.makehumancommunity.org/mpfb.html) character builder: GPL
- MakeHuman characters and clothes, and Poly Haven models, textures and skies: CC0
- [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) voices: Apache 2.0

Films you make are yours.
