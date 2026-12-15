# SceneSlate — Footage cataloging and audio sync for DaVinci Resolve

<img src="sceneslate_logo.png" alt="SceneSlate logo" width="180">

SceneSlate helps filmmakers and assistant editors organize camera footage and separately recorded sound before editing. It catalogs media by **scene, shot, optional sub-shot and take**, lets you rate picture and sound independently, and syncs manually paired clips by comparing their audio waveforms. The catalog stores file references, notes and sync offsets. The original media stays in place without being renamed, modified or duplicated.

[Download for Windows or Linux](https://github.com/ossacolsale/SceneSlate/releases/latest) · [Official project page](https://www.giancarlomangiagli.it/en/sceneslate.html) · [User guide](docs/USER_GUIDE.md)

## Starting the application

Download the standalone executable for your platform. Install **FFmpeg and ffprobe** separately for media decoding and audio synchronization. Windows offers an optional setup prompt. On Linux, install FFmpeg through your package manager.

To run from source, use **Python 3.10+ with Tkinter**. Open `SceneSlate.vbs` on Windows or run `./launch_linux.sh` on Linux. See the [launcher and setup options](docs/USER_GUIDE.md#starting-the-application). The interface is available in English and Italian.

## Typical workflow

1. Browse your camera and sound folders and assign files to scenes, shots and takes.
2. Pair the video and external audio for each take. Listen to the proposed alignment and adjust it in the Sync Editor if needed.
3. Save your catalog, then use **Export…** to make review files or prepare the editing library in Resolve.

## Exporting and editing in DaVinci Resolve

| To do this | Choose this export |
|---|---|
| Prepare a synchronized Media Pool library | **Direct Lua.** In [release 3.12.2](https://github.com/ossacolsale/SceneSlate/releases/tag/v3.12.2), select the scenes, open and save the intended Resolve project, then run the generated command in its Lua console (F6). It creates bins, imports independent clip instances and applies metadata and sync while checking source identity. The direct workflow requires no MAM XML import. |
| Resume a transfer | **Resume Resolve export.** Reopen the same package. SceneSlate verifies completed takes before skipping them. Inspect incomplete imports before retrying. |
| Use the older Resolve handoff | **XML compatibility.** Import the MAM XML and follow the Lua steps in the package. |
| Review or share the catalog | **Reports and review timelines.** Export CSV reports or FCP7 XML review timelines by take, shot or scene. Review XML imports as editable timelines. |

Direct Lua has been tested with DaVinci Resolve Free on Windows. Media and Resolve versions can affect compatibility. Start with one scene and save the destination project before transfer. SceneSlate provides no automatic rollback. See the [step-by-step export guide](docs/USER_GUIDE.md#exporting-and-editing-in-davinci-resolve).

## Limitations

Waveform sync needs overlapping sound in both recordings, typically camera scratch audio and the external recording. Check important takes by listening, especially with noise or repetitive sound. SceneSlate aligns a constant offset. It does not correct recorder drift. Review XML places edits on whole frames and has less timing precision than the offset stored in the catalog.

## Documentation and license

[Recovery and catalog upgrades](docs/USER_GUIDE.md#saving-resuming-and-upgrading) · [CSV, XML and CLI export reference](docs/USER_GUIDE.md#exports) · [Development and tests](docs/USER_GUIDE.md#development-and-automated-tests) · [Changelog, including experimental versions](CHANGELOG.md) · [MIT License for the current source](LICENSE)
