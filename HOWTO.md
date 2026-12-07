# DanceLab Multi-Camera operator guide

> **digiCamControl is required for real camera operation.** Keep it running for real captures, camera preview, motion detection and camera calibration. Rehearsal and simulated calibration work without it. [Download digiCamControl](https://www.digicamcontrol.com/download) · [Installation instructions](#install-and-configure-digicamcontrol)

[Back to quick start](README.md)

- [First rehearsal](#first-rehearsal)
- [Install and launch](#install-and-launch)
- [Install and configure digiCamControl](#install-and-configure-digicamcontrol)
- [Check compatibility before a shoot](#check-compatibility-before-a-shoot)
- [Calibrate a camera](#calibrate-a-camera)
- [Understand validation](#understand-validation)
- [Interpret a calibration report](#interpret-a-calibration-report)
- [Recover from calibration errors](#recover-from-calibration-errors)
- [Optional DMX hardware](#optional-dmx-hardware)
- [Run controls](#run-controls)
- [Settings and presets](#settings-and-presets)
- [Read the timeline](#read-the-timeline)
- [01 · Pixilation](#01--pixilation)
- [02 · Beat Lock](#02--beat-lock)
- [03 · Big Move](#03--big-move)
- [04 · Freeze Pose](#04--freeze-pose)
- [05 · Motion Bend](#05--motion-bend)
- [06 · Strobe Echo](#06--strobe-echo)
- [07 · Chrono Takes](#07--chrono-takes)
- [Review and export](#review-and-export)
- [Protect your settings and files](#protect-your-settings-and-files)
- [Troubleshooting](#troubleshooting)
- [Independent scripts](#independent-scripts)

## First rehearsal

![Big Move simulated dancer and motion meter](docs/screenshots/motion-preview.png)

1. Choose **01 Pixilation**. Leave the bottom selector on **Rehearsal**. No camera, cable or DigiCamControl is needed.

1. Set **Interval** to 3 seconds and **Frame limit** to 3. Scroll inside Run settings if the last controls are below the fold. Leave shutter at 1/250 and ISO at 800.

1. Click **Start rehearsal**. After the initial delay the worker schedules three frames. Settings lock while the run is active. Wait for **Complete**.

1. Scroll to **Session review**. Look for three saved frames, open a thumbnail and inspect the log. Gray mock images represent brightness. The moving figure appears in Preview.

1. Choose **03 Big Move** and click **Preview**. Watch the motion score rise as the simulated dancer moves. Click **Stop** before changing modes.

> For an early live test, set a one-frame limit. Zero means unlimited for both frame and minute limits. A wait for a manual take can outlast the minute limit.

## Install and launch

Use Windows 10 or 11 with Python 3.11 or newer. Open PowerShell in the project folder. If the scripts already work, use the same Python environment and skip installation.

```powershell
cd C:\projects\dancelab\DanceLab-MultiCamera
py -3 --version
py -3 -m pip install -r requirements.txt
```

Launch the console from PowerShell. Keep this terminal open throughout the shoot.

```powershell
py -3 control_panel.py
```

The default browser opens <a href="http://127.0.0.1:8766/">http://127.0.0.1:8766/</a>. If another program uses this port, choose a free port and use the address printed in the terminal.

```powershell
py -3 control_panel.py --port 8767 --no-browser
```

The console is local to this PC. It needs no cloud account. Do not expose the port to the network. Use one console and one capture program at a time. Stop any command-line run before opening the same devices here.

To finish, click Stop, wait for the worker to exit and verify the light is off. Then press Ctrl+C in the server terminal. Closing a browser tab alone does not shut down the server.

## Install and configure digiCamControl

1. Open the [official digiCamControl downloads page](https://www.digicamcontrol.com/download) and choose **digiCamControl Stable Version**. Virtual Webcam and LightBox are separate products.
2. Run the downloaded Windows setup executable, follow the installer prompts and install any required components it offers. DanceLab’s Python dependency installer does not install digiCamControl.
3. Connect one camera by USB, switch it on and launch digiCamControl. Select the camera and confirm it responds. Close other programs that might control it.
4. In digiCamControl, open **Settings → Webserver**. Enable the web server and **Allow interaction via web server**. Use port **5513** and keep digiCamControl open. See the [official settings guide](https://digicamcontrol.com/learn/userguide/settings).
5. Select **Save to PC**, choose a writable session folder and set the camera to JPEG. For calibration, use a fresh empty folder for each pass.
6. Start DanceLab and click **Check devices** while idle. Look for **DCC online** and **Camera responding**. If either check fails, verify USB and open [the local digiCamControl server](http://127.0.0.1:5513/) on the same PC. DanceLab’s own console uses port **8766**.

## Check compatibility before a shoot

Multi-camera means stored profiles for different cameras used one at a time. Connect one camera and select it in DigiCamControl. The console does not verify its serial number. A saved profile cannot add live view to a camera that lacks it.

1. Use a writable Windows folder. Install Python 3.11 or newer with the Python launcher and Tcl/Tk. Run `py -3 -m tkinter` to check that a test window opens, then close it. If the command fails, modify the Python installation to include Tcl/Tk.

1. Start in Rehearsal. For hardware use, enable DigiCamControl's web server on port 5513. Select Check devices. DCC online means a session request succeeded. A shutter value confirms exposure readback. Neither guarantees live view, JPEG transfer or reliable capture.

1. For a normal camera test choose Pixilation, Camera only and a frame limit of 1. Check the actual image, focus, exposure, file location and log. Test Preview separately before choosing a motion trigger. If only normal capture works, use interval modes.

1. Close the console before calibration. Leave DigiCamControl open. A complete normal and live-view calibration uses 30 photographs and two empty folders. Use a charged battery, adequate card space and a stable USB connection.

When moving from the original edition, keep your old folder intact. This edition uses port 8766, separate presets and a different output root. Do not copy an old studio.toml over the new one. The new lighting defaults are intentionally disabled.

## Calibrate a camera

This edition works with one camera at a time through DigiCamControl. Check that your model supports remote capture, manual shutter readback and JPEG transfer. Live view capture is a separate capability. No external flash, DMX cable or particular camera model is required.

1. Stop the console and any other capture programs. Double-click **Calibrate Camera.bat**. Choose 1 for simulated practice or 2 for real measurement. Practice never changes profiles.

1. For a real run, connect USB and open DigiCamControl. Enable Webserver at 127.0.0.1 port 5513. Select the camera and a fresh empty local folder. Use a filename counter and Save to PC. Select JPEG only, manual mode, 1/125 s, fixed ISO, manual focus, no self-timer, no bracketing and flash off. Close any existing live view. The wizard reads the exposure without changing it.

1. Enter a unique name for the camera and USB setup. Choose normal first. Use the same name with a different empty folder for live view if supported. Enter a known display delay only if measured. Otherwise accept 0.

1. Type READY. Aim the camera squarely at the monitor in landscape orientation. Frame the two yellow rails with space on either side and keep the moving cyan stripe clear. Fill most of the image with the display and keep the camera steady. Avoid reflections, clipping and coloured objects. Use a single screen without mirrored output.

1. Press Space to take 15 photographs. The cyan stripe moves across the monitor under steady screen illumination. Escape stops after the current exposure and transfer. The wizard opens and closes live view only for the live-view pass.

1. Read the validation result. Only a PASS can be saved. Type SAVE to activate that mode. Repeat for the other mode if needed. Option 3 switches saved profiles by name. Restart the console after changing profiles. Confirm the active name after changing bodies. Selection is manual.

Restore your normal shooting folder in DigiCamControl after testing. The calibration JPEGs stay in the folder you chose. The console uses its own per-mode output paths. Keep camera_profiles.json local and review logs/calibration_*.json for individual measurements.

## Understand validation

The first 10 images estimate median command-to-shutter delay. Position between the rails represents elapsed time. The wizard subtracts half the exposure and adds any known monitor delay. The spread is the 95th percentile absolute deviation from the median. The JPEG cycle is the 90th percentile from command to file notification across all 15 shots.

Five fresh images test the estimate. At least four must be within 1.5 times the fitted spread, with a minimum tolerance of 35 ms and maximum 150 ms. No error may exceed twice the tolerance. Absolute value of the median signed error must be at most the larger of 25 ms or 65% of tolerance. The fit also rejects excessive spread, outliers, invalid targets and repeated file names. These are engineering thresholds, not a guarantee of absolute accuracy.

A consistent display delay can pass validation and still bias the estimate. A 60 Hz display updates about every 16.7 ms. Refresh, display buffering, camera scan direction and screen geometry matter. Repeat if results drift. Never infer shutter delay from JPEG transfer alone. Recalibrate when changing camera, computer, display, USB path or DCC settings.

## Interpret a calibration report

Each JSON report records the camera name, command, simulation flag, display correction and samples. Each sample contains filename, shutter estimate, exposure seconds and JPEG cycle. A completed calculation includes the fitted values and five signed validation errors. Positive errors mean the measured shutter was later than predicted. A failed or cancelled pass may contain only partial samples and a failure description.

Example: a fitted delay of 200 ms and spread of 20 ms gives a 35 ms tolerance. Errors of +8, −5, +12, +4 and +41 ms put four shots inside tolerance. The largest miss is below 70 ms and the median signed error is +8 ms. This passes if the training checks also succeed. A consistent +50 ms shift fails. Never add the JPEG transfer time to the shutter estimate.

Every file must have a unique name. Estimated delays must be positive and below 2.1 s. The measured cycle cannot be more than 20 ms shorter than the estimated shutter delay. Training spread must stay below the larger of 100 ms or 65% of the median. The final checks also limit spread to 150 ms and any training deviation to 250 ms.

The stripe takes 2.5 s to cross the rails. The camera command is sent roughly 300 ms into the sweep. Keep both rails vertical, separated by more than a third of the photograph width. The decoder rejects positions near either end. Do not enter an assumed refresh interval as display correction. Use a separately measured display delay or leave it at zero.

For a JPEG cycle p90 of 1.8 s, try 2.5 to 3 s spacing initially. At 120 BPM, every four beats gives 2 s, while every six gives 3 s. Check real transfer times after changing compression, resolution or exposure. The console warns about short intervals but does not change them for you.

## Recover from calibration errors

**Folder rejected or duplicate JPEG names**

Create a new local folder for each pass. Select it in DigiCamControl and enable a filename counter. Keep earlier images intact. Avoid RAW plus JPEG during measurement.

**Cannot read target**

Examine the last JPEG. Both yellow rails and the cyan stripe must be separated, sharp and visible. Move closer, square the camera to the display, reduce glare and avoid clipping. Adjust ISO or aperture before trying again. Keep exposure at 1/50 s or faster.

**Outside timing range or impossible timing**

Disable self-timer, autofocus delays, bracketing and exposure delay. Close screen mirroring and other camera controllers. Check for an unexpected camera or a stale file. Very slow combinations may be outside this tool's range.

**Live view fails**

Close other live-view windows and verify remote live-view capture in DigiCamControl. Keep the normal profile if it works. Do not copy the normal delay into the live-view slot.

**Validation fails**

Keep the previous profile. Check repeats for lighting changes, screen refresh artifacts, USB interruptions and inconsistent shutter speed. Repeat the complete pass in a fresh folder. Compare two runs before timing-critical work.

## Optional DMX hardware

The default configuration contains no fixture map and opens no serial port. Without DMX, lighting diagrams are simulations only. Pose cues and strobe copies need appropriate hardware. Motion Bend records ambient blur. Calibration never sends any lighting commands.

For future integration, configure your actual driver (open_dmx or enttec_pro), serial port and fixture definitions in studio.toml using the channel map from your device manual. The generic fixture interface is in dancelab/dmx.py. Set enabled in the dmx section only after checking the mapping. Restart the server. Camera + DMX requires a passing timing profile for the requested command. Screen calibration does not verify lighting response or synchronization.

## Run controls

**Rehearsal**

Uses a mock camera and dummy DMX. Saves test JPGs and logs under logs. Beat Lock can still play a selected WAV through the PC.

**Camera only**

Changes the real DCC session and exposure and triggers the shutter. Leaves DMX untouched. Existing room light or independent lighting determines the image.

**Camera + DMX (optional)**

Uses the real camera and light driver. Read the confirmation before starting. The console returns to Rehearsal after the worker finishes.

**Preview**

Opens live view and a motion meter without firing the shutter or enabling DMX. Rehearsal uses the simulated dancer. Either hardware selection opens real live view. Stop Preview before starting a run. During motion-triggered capture the detector shares its feed with the console. Normal interval capture avoids live view to preserve the calibrated timing.

**Stop**

Requests cancellation of the current panel run. A sent shutter command cannot be recalled. File transfer and cleanup may continue. Scheduled light can persist while the session closes. Use Blackout for immediate light cancellation.

**Blackout**

Requests all-zero DMX output on the next refresh and cancels the active panel run. The latch persists until the worker exits. It cannot control a separate script, independent light source or a fixture that has lost communication. Verify darkness physically.

During a run keep the console connected. After 15 seconds without a console status poll, the server requests blackout and cancellation. Other open console tabs can keep the session alive. A sleeping PC or background browser throttling may interrupt a shoot. The guide tab sends no status polls.

## Settings and presets

Use the sliders or type exact values. Open **Advanced settings** for the remaining controls. Changes apply to the next run. Save before changing modes or reloading the page. **Reset** returns to the startup TOML values.

**Save** creates a named preset for the current mode. Enter an existing name to replace it after confirmation. Select it in the preset list to recall it. **Delete** removes the selected named preset after confirmation. These actions affect `panel_presets.json` only. The destination selector is never stored in a preset.

The console passes settings to the original runner using temporary overrides. Less common options such as smoke, custom session folders, camera aperture, ROI and light cycles remain in the original files. Stop the server before changing TOML and restart it afterwards. Keep a backup of custom values.

## Read the timeline

Change a setting to redraw the plan. Pixilation shows up to six frames and their brightness cycle. Blue dots indicate pose cues. Beat Lock aligns beat numbers, amber light pulses and green capture markers. Chrono Takes separates the countdown, numbered frames and light. Time starts at the first frame. The countdown and pulse widths are schematic.

Big Move and Freeze Pose use an illustrative blue motion trace. The dashed amber line marks the movement threshold. Big Move triggers on the rising crossing. Freeze Pose waits for the score to fall to the green still threshold and stay there for the shaded hold period. The trigger marks a decision, before camera latency. Use Preview for actual motion readings.

Motion Bend and Strobe Echo show the light envelope within the shutter interval. Dashed lines mark timing margins. The graph predicts commanded light, not measured output. Verify actual exposure in the session log.

**Window sync** surrounds a fast exposure with extra light on both sides. **Inside sync** places a light program inside a longer exposure. The active profile supplies separate normal and live view estimates. Uncalibrated previews are illustrative.

Choose an interval longer than the measured JPEG cycle. Allow extra time for longer exposures and changing transfer speeds.

## 01 · Pixilation

![Pixilation interval sequence](docs/screenshots/pixilation.png)

Use for stop motion or a pose sequence. Start at 3 s, 1/250, ISO 800. With optional DMX enabled, turn on **Pose cue light** for three startup blinks followed by a soft blink before each scheduled shot. Set **Cue lead time (s)** to give the dancer time to hold still. The default is 0.6 s. Off leaves normal capture lighting unchanged. In Advanced settings enter levels such as `1,0.5,1` to repeat a brightness cycle. The graph repeats your level cycle. Select inside sync only with a sufficiently slow shutter and controlled ambient light.

## 02 · Beat Lock

![Beat Lock beat grid](docs/screenshots/beat-lock.png)

Enter a PCM WAV path on this PC or leave it empty for manual count-in. Enter the tempo and first beat offset in seconds. At 120 BPM, every two beats gives only 1 s between photographs. Try every four beats for 2 s. Calculate spacing as `60 × beats / BPM`.

Use Advanced settings to select the start and end bars for a file, beats per bar, offset and audio delay. End bar 0 follows the track. A blank file uses a count-in and needs a run limit or manual Stop. Pulse all beats also lights uncaptured beats. The graph represents a downbeat capture. Verify alignment in rehearsal and then on a short live run. This mode remains unverified on the real camera.

## 03 · Big Move

![Big Move threshold crossing](docs/screenshots/big-move.png)

Capture the movement after a threshold crossing. For this room use difference detection, pixel threshold 12, movement threshold 8% and room lights on. The comparison measures the changed fraction of the image. Preview stillness, gestures and full moves. Place the threshold between small and large movements. Lower it if nothing fires. Increase it if small gestures trigger.

Cooldown suppresses repeat shots. Burst frames adds photographs after each trigger, subject to camera transfer time. For the mock dancer, select greenscreen under Advanced settings. It measures changing silhouette area, so the scores differ from room measurements.

## 04 · Freeze Pose

![Freeze Pose movement and hold thresholds](docs/screenshots/freeze-pose.png)

Start with movement above 8% for 0.3 s, then stillness at or below 2% for 0.35 s. Hold the pose beyond the shutter delay. Lengthen Hold for deliberate pauses. Raise Still slightly if hair or breathing prevents capture. Turn Require move off to use stillness alone. Use greenscreen for the mock dancer and difference for this room.

## 05 · Motion Bend

![Motion Bend rear burst](docs/screenshots/motion-bend.png)

Start at 0.5 s, ISO 100, interval 3 s. With camera only, adjust continuous light for the intended blur. The following programs require optional lighting. Rear burst puts the sharp pose at the end of a trail. Front burst anchors the start. Comet in and out change brightness gradually. Continuous gives an even blur. Sweep moves between A and B. Pulse trail adds flashes above the baseline.

Use the advanced controls belonging to the chosen program. For a rear burst, adjust trail level, burst level and burst duration. Sweep changes lamp selection while the overall level may stay flat. Motion trigger switches to live-view calibration. Preview first and check that the scene is bright enough for detection.

## 06 · Strobe Echo

![Strobe Echo pulse timing](docs/screenshots/strobe-echo.png)

For repeated copies you need timed lighting. With camera only, expect ambient blur. With compatible DMX lighting, start with software source, 1 s, ISO 100, six echoes, 30 ms pulse and 4 s interval. The dancer should travel across the frame so copies separate. Echoes 0 selects rate in Hz. Reduce echo count or increase shutter duration if pulses are too close. Base level adds a connecting trail. Avoid overlapping bright copies.

Fixture source uses a free-running hardware strobe. Its value is a fixture control value, not a frequency. The graph shows the output envelope and cannot predict pulse phase or exact count. Use software for a specified number of flashes.

## 07 · Chrono Takes

![Chrono Takes numbered frames](docs/screenshots/chrono-takes.png)

Start with 12 frames at 2 s intervals, 1/500 and ISO 800. Set First take to an unused number. For one sequence set Takes to 1. With Between takes set to Enter, start the run, then click **Start Take001** or the displayed number when everyone is ready. With DMX enabled, countdown blinks precede capture. Without DMX, the countdown delay still applies. Auto uses the configured pause between takes.

Hold keeps light on through the take. Window lights each frame separately. A frame limit can end a take early. The panel checks for existing numbered folders before live runs. If Take001 exists, select the next unused number. The standalone script still follows its configured first take.

## Review and export

Scroll below the console. Choose a session or refresh history after an independent script run. Click a frame to enlarge it. The mock camera saves small gray brightness samples. For real shoots, originals remain in the configured folder under `C:\DanceLab-MultiCamera`. Chrono Takes adds a numbered subfolder.

**Download CSV** exports frame, wall clock, relative time, trigger, detail, sync, light, exposure, filename and status. The on-screen log shows recent text. Full .log and .csv files live in the project logs folder. Panel captures also store a .json snapshot with settings and target. Use the file name and folder to locate an original if its preview is unavailable.

## Protect your settings and files

Back up camera_profiles.json, panel_presets.json, studio.toml and any customized mode configurations before upgrading. Keep logs and photographs private. The calibration report may include filenames and local paths. The repository ignores generated profiles, presets and logs. Changes to tracked TOML files remain visible to Git.

Choose a descriptive name such as Studio body USB-A. Saving the same name and command replaces only that measurement. The other command remains available. Switching profiles does not switch the camera inside DigiCamControl. Restart the panel and verify the name before each session.

To recover from a damaged JSON file, stop the server, rename the affected file to preserve it and restore a known good backup. With no profile file the console starts uncalibrated. Recalibrate before enabling synchronized hardware. Keep the server local and do not forward port 8766.

## Troubleshooting

**Console will not open**

Check the terminal for missing packages or a busy port. Use the exact printed 127.0.0.1 address. Opening panel.html directly bypasses the server.

**DCC offline or camera unknown**

Check USB, wake the camera, confirm DCC sees it and check port 5513. Verify M mode and bracketing off. Restart DCC if Save to PC was changed.

**Optional DMX port absent or access denied**

Check Device Manager and the FTDI cable. Close other DMX programs and stop independent scripts normally. Verify the optional fixture display and cabling. Do not start another worker while one is stopping.

**Dark frames or slow transfer**

Check shutter and ISO in the log and EXIF, JPG transfer, fixture mode and timing profile. Increase the interval. A normal capture profile cannot substitute for the live-view profile.

**Meter remains low**

Use room light and difference detection without a green screen. For the simulated green background choose greenscreen. Keep the camera still and check that the dancer fills enough of the image.

**Session appears stuck**

Check for a waiting take, a threshold that is never reached, a pending file or unlimited limits. Stop and let the worker finish. If lights remain active, use Blackout and the physical cutoff. Check the terminal and latest log before restarting.

**Missing thumbnails**

Check the saved folder and filename. Moved images, older mock sessions, custom output paths or non-JPG formats may prevent local review. The CSV remains available.

## Independent scripts

All seven numbered Python entry points remain available. Close the active console run first. For an independent mock test use the following command from the project directory.

```powershell
py 01_pixilation.py --mock --set run.max_frames=3
```

Use `--help` for command-line options. Named console presets do not modify the scripts or their default files.
